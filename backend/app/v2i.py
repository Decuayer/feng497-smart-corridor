"""Verify signed V2I frames (shared/contracts v2i_emergency_raw, DRAFT: format owner Tolga).

The backend is the only place that turns a raw frame into a verified emergency_request. A frame
is accepted only if
1. its key is known and belongs to the vehicle named in the frame,
2. the HMAC-SHA256 over the exact frame bytes matches,
3. it is fresh (``issued_at`` within V2I_MAX_AGE_S) and its counter is higher than the last one
   (no replay),
4. a cancel refers to the active trip.

An update for an unknown trip starts it: after a backend restart an ambulance that is already on
its way must get its green wave back.
"""

import base64
import binascii
import hashlib
import hmac
import time
from datetime import datetime, timedelta, timezone

from . import config
from .contracts.models import EmergencyRequest, V2iEmergencyRaw, V2iFrame
from .registry import require_light


class V2iRejected(ValueError):
    """The frame is not trustworthy. `request_id` is set once the signature was valid."""

    def __init__(self, reason: str, request_id: str | None = None) -> None:
        super().__init__(reason)
        self.request_id = request_id


def parse_keys(spec: str) -> dict[str, bytes]:
    """V2I_KEYS = "vehicle_id:hex_key;vehicle_id:hex_key", keys of 32 bytes or more."""
    keys = {}
    for entry in (e.strip() for e in spec.split(";")):
        if not entry:
            continue
        vehicle, _, hex_key = entry.rpartition(":")
        try:
            key = bytes.fromhex(hex_key)
        except ValueError:
            key = b""
        if not vehicle or len(key) < 32:
            raise ValueError(f"bad V2I_KEYS entry for {vehicle!r} (expected vehicle_id:64+ hex)")
        keys[vehicle] = key
    return keys


def sign(frame: dict | bytes, key: bytes) -> dict:
    """Frame fields of v2i_emergency_raw, as a transponder builds them (demo and tests)."""
    if isinstance(frame, dict):
        import json

        frame = json.dumps(frame, separators=(",", ":")).encode()
    return {
        "frame": base64.b64encode(frame).decode(),
        "algorithm": "hmac_sha256",
        "signature": hmac.new(key, frame, hashlib.sha256).hexdigest(),
    }


class V2iVerifier:
    def __init__(self, keys: dict[str, bytes]) -> None:
        self.keys = keys
        self._counter: dict[str, int] = {}
        self._trip: dict[str, str] = {}  # vehicle -> request_id of its active trip

    def verify(self, raw: V2iEmergencyRaw, now: datetime | None = None) -> EmergencyRequest:
        now = now or datetime.now(timezone.utc)
        key = self.keys.get(raw.key_id)
        if key is None:
            raise V2iRejected("unknown key")
        try:
            frame_bytes = base64.b64decode(raw.frame, validate=True)
        except binascii.Error:
            raise V2iRejected("frame is not Base64") from None
        expected = hmac.new(key, frame_bytes, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, raw.signature):
            raise V2iRejected("wrong signature")
        # From here on the sender holds the key: the content may be named in logs.
        try:
            frame = V2iFrame.model_validate_json(frame_bytes, strict=True)
            route = [r.root for r in frame.route_intersection_ids or []]
            for iid in route:
                require_light(iid)
        except ValueError as exc:
            raise V2iRejected(f"signed frame has invalid content ({type(exc).__name__})") from None
        rid = str(frame.request_id)
        if frame.vehicle_id != raw.key_id:
            raise V2iRejected("the key belongs to another vehicle", rid)
        if abs(now - frame.issued_at) > timedelta(seconds=config.V2I_MAX_AGE_S):
            raise V2iRejected("frame is too old or from the future", rid)
        if frame.counter <= self._counter.get(frame.vehicle_id, -1):
            raise V2iRejected("counter not increasing (replay)", rid)
        if frame.request_type == "cancel" and self._trip.get(frame.vehicle_id) != rid:
            raise V2iRejected("cancel without an active request", rid)

        self._counter[frame.vehicle_id] = frame.counter
        if frame.request_type == "cancel":
            self._trip.pop(frame.vehicle_id, None)
        else:
            self._trip[frame.vehicle_id] = rid
        body = {
            "request_id": rid,
            "vehicle_id": frame.vehicle_id,
            "vehicle_type": frame.vehicle_type,
            "request_type": frame.request_type,
            "priority": frame.priority or 1,
            "channel": raw.channel,
            "position": frame.position.model_dump() if frame.position else None,
            "speed_mps": frame.speed_mps,
            "heading_deg": frame.heading_deg,
            "approaching_intersection_id": route[0] if route else None,
            "route_intersection_ids": route,
            "auth": {
                "verified": True,
                "method": "hmac_sha256",
                "verified_by": "backend",
                "key_id": raw.key_id,
            },
        }
        return EmergencyRequest.model_validate({k: v for k, v in body.items() if v is not None})

    def forget_trip(self, vehicle_id: str) -> None:
        self._trip.pop(vehicle_id, None)


class ActiveTrips:
    """Request ids the gateway accepts as a reason for preemption, with their last update."""

    def __init__(self) -> None:
        self.active: dict[str, tuple[EmergencyRequest, float]] = {}  # vehicle -> (request, seen)
        self.ended: dict[str, float] = {}  # request_id -> end time (recovery commands follow)

    def update(self, req: EmergencyRequest) -> None:
        now = time.monotonic()
        old = self.active.get(req.vehicle_id)
        if old and old[0].request_id != req.request_id:
            self.ended[str(old[0].request_id)] = now
        if req.request_type == "cancel":
            self.active.pop(req.vehicle_id, None)
            self.ended[str(req.request_id)] = now
        else:
            self.active[req.vehicle_id] = (req, now)

    def expired(self) -> list[EmergencyRequest]:
        """Trips without an update for EMERGENCY_TIMEOUT_S: the vehicle is gone or out of range."""
        limit = time.monotonic() - config.EMERGENCY_TIMEOUT_S
        return [req for req, seen in self.active.values() if seen < limit]

    def is_active(self, request_id: str) -> bool:
        return any(str(r.request_id) == request_id for r, _ in self.active.values())

    def is_known(self, request_id: str) -> bool:
        """Active, or ended recently enough for a recovery command."""
        limit = time.monotonic() - config.RECOVERY_WINDOW_S
        self.ended = {r: t for r, t in self.ended.items() if t >= limit}
        return request_id in self.ended or self.is_active(request_id)
