"""Live IZUM cameras: latest observation, 1 Hz lane history and health. OBSERVABILITY ONLY.

Kept apart from TrafficState on purpose: nothing here feeds the intersection state, the AI, the
signal gateway, the emergency logic or the KPIs (docs/decisions/0006-live-camera-observability.md).
Everything is bounded: CAMERA_MAX_TRACKED cameras, CAMERA_HISTORY_LEN samples per lane, the
latest boxes only, and at most CAMERA_WS_MAX_HZ `camera` events per camera and second.

Camera fleet (docs/decisions/0007-camera-fleet.md): most cameras are snapshot cameras that send
one observation every few minutes. Freshness is judged per camera: STALE after
max(CAMERA_STALE_AFTER_S, CAMERA_STALE_K x expected interval), the interval taken from the
message's `sampling` block, else from the registry, else a 2 Hz stream.
"""

import re
import time
import uuid
from collections import Counter, OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import NamedTuple

from . import config
from .contracts.models import CameraFlow, CameraHealth, CameraObservation
from .messages import Message
from .models import (
    CameraDetail,
    CameraHealthEvent,
    CameraHistoryPoint,
    CameraLaneInfo,
    CameraSummary,
)
from .registry import CAMERAS

CAMERA_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
UP = frozenset({"ONLINE", "DEGRADED"})
DOWN = frozenset({"OFFLINE", "FROZEN", "BACKOFF", "STALE"})  # STALE: derived here
MAX_LANES = 32  # as the schema's lanes.maxItems
REASONS = ("bad_topic", "invalid", "topic_mismatch", "provenance_mismatch", "over_cap", "error")
LABELS = {
    "live_izum": "LIVE · IZUM camera",
    "recorded_izum": "RECORDED · IZUM camera",
    "synthetic": "SYNTHETIC",
}


class CameraRejected(ValueError):
    """A camera message that is counted (by reason) and dropped."""

    def __init__(self, reason: str, text: str) -> None:
        super().__init__(text)
        self.reason = reason


class Transition(NamedTuple):
    """The camera went down (stale, offline, frozen, backoff) or came back up."""

    camera_id: str
    down: bool
    state: str
    previous: str | None
    outage: str  # one correlation id from "down" to "up"
    synthetic: bool


EMERGENCY_CLASSES = ("ambulance", "fire_truck")


class Changes(NamedTuple):
    """What the hub sends after a camera message or a housekeeping tick."""

    camera: dict | None = None  # `camera` WebSocket event
    health: dict | None = None  # `camera_health` WebSocket event
    transition: Transition | None = None  # one backend log event
    sightings: tuple = ()  # emergency vehicles the camera saw: observability log events only


@dataclass
class _Camera:
    camera_id: str
    since: float  # clock when it was first seen: the stale timer starts there
    source: str | None = None
    synthetic: bool = False
    link: dict | None = None  # intersection of the last message (unregistered cameras)
    reported: str | None = None  # last state the edge reported
    reason: str | None = None
    fps: float | None = None
    availability: float | None = None
    observation: dict | None = None
    detections: list = field(default_factory=list)  # the latest picture only
    last_obs: float | None = None  # clock of the last observation
    history: dict[str, deque] = field(default_factory=dict)  # lane id -> (ts, count, ...)
    last_second: int | None = None
    last_ws: float = float("-inf")
    dirty: bool = False
    effective: str | None = None  # state last shown (STALE included)
    stale: bool = True
    group: str | None = None  # "up" / "down" / None (not known yet)
    outage: str | None = None
    sampling: dict | None = None  # the latest `sampling` block the edge sent
    flow: dict[int, dict] = field(default_factory=dict)  # window_s -> latest flow bin
    flow_bins: dict[int, deque] = field(default_factory=dict)  # window_s -> bins, oldest first
    sighted: dict[str, float] = field(default_factory=dict)  # class -> clock of the last event


class CameraStore:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        if min(config.CAMERA_STALE_AFTER_S, config.CAMERA_WS_MAX_HZ, config.CAMERA_STALE_K) <= 0:
            raise ValueError(
                "CAMERA_STALE_AFTER_S, CAMERA_STALE_K and CAMERA_WS_MAX_HZ must be positive"
            )
        if min(config.CAMERA_HISTORY_LEN, config.CAMERA_MAX_TRACKED) < 1:
            raise ValueError("CAMERA_HISTORY_LEN and CAMERA_MAX_TRACKED must be at least 1")
        self.clock = clock
        self.registry = CAMERAS
        self.cams: dict[str, _Camera] = {}
        self.received = 0
        self.duplicates = 0
        self.rejected: Counter[str] = Counter()
        self._seen: OrderedDict[uuid.UUID, None] = OrderedDict()

    # ---- checks ------------------------------------------------------------------------
    def reject(self, reason: str, text: str) -> CameraRejected:
        self.rejected[reason] += 1
        return CameraRejected(reason, text)

    def check_topic(self, camera_id: str) -> None:
        """Called first for every message on edge/cameras/{camera_id}/..."""
        self.received += 1
        if len(camera_id) > 64 or not CAMERA_ID.match(camera_id):
            raise self.reject("bad_topic", "camera id in the topic is malformed")

    def _check(self, camera_id: str, msg: Message) -> None:
        body: CameraObservation | CameraHealth = msg.body
        # The topic is what the broker ACL protects, so the payload must agree with it.
        if body.camera_id != camera_id:
            raise self.reject("topic_mismatch", "camera_id in topic and payload differ")
        if (body.source == "synthetic") != bool(msg.env.synthetic):
            raise self.reject("provenance_mismatch", "payload source and envelope synthetic differ")
        if isinstance(body, CameraObservation) and (body.source == "recorded_izum") != bool(
            body.recorded_at
        ):
            raise self.reject("provenance_mismatch", "recorded_at belongs to a recording only")

    def _is_duplicate(self, message_id: uuid.UUID) -> bool:
        if message_id in self._seen:
            self.duplicates += 1
            return True
        self._seen[message_id] = None
        if len(self._seen) > config.SEEN_MESSAGES:
            self._seen.popitem(last=False)
        return False

    def _track(self, camera_id: str) -> _Camera:
        cam = self.cams.get(camera_id)
        if cam is None:
            # Registered cameras are always tracked; others only up to the cap.
            if camera_id not in self.registry and len(self.cams) >= config.CAMERA_MAX_TRACKED:
                raise self.reject("over_cap", f"more than {config.CAMERA_MAX_TRACKED} cameras")
            cam = self.cams[camera_id] = _Camera(camera_id, self.clock())
        return cam

    # ---- ingestion -----------------------------------------------------------------------
    def observe(self, camera_id: str, msg: Message) -> Changes:
        """Store a parsed camera_observation. Raises CameraRejected."""
        self._check(camera_id, msg)
        if self._is_duplicate(msg.env.message_id):
            return Changes()
        cam = self._track(camera_id)
        body: CameraObservation = msg.body
        now = self.clock()
        self._provenance(cam, msg)
        cam.reported, cam.fps = body.health.state, body.health.fps
        cam.availability, cam.last_obs = body.health.availability, now
        if body.sampling:
            cam.sampling = body.sampling.model_dump(mode="json", exclude_none=True)
        cam.observation = {
            "ts": msg.env.timestamp,
            "frame_captured_at": body.frame_captured_at,
            "recorded_at": body.recorded_at,
            "frame_age_ms": body.frame_age_ms,
            "counts_by_class": body.counts_by_class,
            "stopped": body.stopped,
            "lanes": [_lane(lane) for lane in body.lanes[:MAX_LANES]],
            "model": body.model,
            "timing": body.timing,
        }
        cam.detections = [d.model_dump(mode="json") for d in body.detections]
        if body.flow is not None:  # a completed count bin (tracking cameras only)
            self._store_flow(cam, body.flow.model_dump(mode="json"))
        self._sample(cam, msg.env.timestamp, now)
        transition, health = self._update_state(cam)
        cam.dirty = True
        sightings = self._sightings(cam, body, msg.env.timestamp, now)
        return Changes(self._ws_camera(cam, now), health, transition, sightings)

    def _intersection_id(self, cam: _Camera) -> str | None:
        reg = self.registry.get(cam.camera_id)
        inter = (reg or {}).get("intersection") or cam.link or {}
        return inter.get("intersection_id") if isinstance(inter, dict) else None

    def _sightings(self, cam: _Camera, body, ts, now: float) -> tuple:
        """An ambulance or fire truck in the picture, at most one event per class and camera
        per CAMERA_EV_SIGHTING_COOLDOWN_S. Only a model that supports the class can report it
        (null counts stay unknown). OBSERVABILITY ONLY: nothing here reaches control/..., the
        preemption manager or the AI (ADR 0006, ADR 0008)."""
        out = []
        counts = body.counts_by_class or {}
        for cls in EMERGENCY_CLASSES:
            n = counts.get(cls) if isinstance(counts, dict) else getattr(counts, cls, None)
            if not n:
                continue
            if now - cam.sighted.get(cls, float("-inf")) < config.CAMERA_EV_SIGHTING_COOLDOWN_S:
                continue
            cam.sighted[cls] = now
            out.append({"camera_id": cam.camera_id, "class": cls, "count": int(n),
                        "observed_at": str(ts), "synthetic": cam.synthetic,
                        "intersection_id": self._intersection_id(cam)})  # fmt: skip
        return tuple(out)

    def on_health(self, camera_id: str, msg: Message) -> Changes:
        """Store a parsed camera_health. Retained, so it comes again after every reconnect: no
        duplicate check, and an unchanged state sends nothing."""
        self._check(camera_id, msg)
        cam = self._track(camera_id)
        body: CameraHealth = msg.body
        self._provenance(cam, msg)
        cam.reported, cam.reason, cam.availability = body.state, body.reason, body.availability
        if body.sampling:
            cam.sampling = body.sampling.model_dump(mode="json", exclude_none=True)
        transition, health = self._update_state(cam)
        return Changes(None, health, transition)

    def tick(self) -> list[Changes]:
        """Once per second (Hub.housekeeping): stale flags and coalesced `camera` events."""
        now, out = self.clock(), []
        for cam in self.cams.values():
            transition, health = self._update_state(cam)
            camera = self._ws_camera(cam, now) if cam.dirty else None
            if camera or health or transition:
                out.append(Changes(camera, health, transition))
        return out

    def _provenance(self, cam: _Camera, msg: Message) -> None:
        cam.source, cam.synthetic = msg.body.source, bool(msg.env.synthetic)
        cam.link = msg.body.intersection.model_dump() if msg.body.intersection else None

    def _sample(self, cam: _Camera, ts: datetime, now: float) -> None:
        """1 Hz history per lane: the last observation of each second is kept."""
        second = int(now)
        same = second == cam.last_second
        cam.last_second = second
        for lane in cam.observation["lanes"]:
            history = cam.history.get(lane["id"])
            if history is None:
                if len(cam.history) >= MAX_LANES:
                    continue
                history = cam.history[lane["id"]] = deque(maxlen=config.CAMERA_HISTORY_LEN)
            point = (ts, lane["count"], lane["stopped"], lane["queue_m"])
            if same and history:
                history[-1] = point
            else:
                history.append(point)

    def _update_state(self, cam: _Camera) -> tuple[Transition | None, dict | None]:
        now = self.clock()
        last = cam.since if cam.last_obs is None else cam.last_obs
        cam.stale = now - last > self.stale_after(cam.camera_id)
        reported = cam.reported
        # A reported fault says more than "no data"; otherwise no data means STALE.
        effective = reported if reported in DOWN or not cam.stale else "STALE"
        if effective == cam.effective:
            return None, None
        previous, cam.effective = cam.effective, effective
        health = self._ws_health(cam, previous)
        group = "up" if effective in UP else "down" if effective in DOWN else None
        if group is None or group == cam.group:
            return None, health
        before, cam.group = cam.group, group
        if before is None and group == "up":
            return None, health  # first sighting of a healthy camera: nothing to log
        if group == "down":
            cam.outage = str(uuid.uuid4())
        outage = cam.outage or str(uuid.uuid4())
        if group == "up":
            cam.outage = None
        transition = Transition(
            cam.camera_id, group == "down", effective, previous, outage, cam.synthetic
        )
        return transition, health

    # ---- views -------------------------------------------------------------------------
    def _ws_camera(self, cam: _Camera, now: float) -> dict | None:
        """The `camera` event, or None while the camera's rate limit holds it back."""
        if now - cam.last_ws < 1.0 / config.CAMERA_WS_MAX_HZ:
            return None
        cam.last_ws, cam.dirty = now, False
        return self.summary(cam.camera_id).model_dump(mode="json")

    def _ws_health(self, cam: _Camera, previous: str | None) -> dict:
        return CameraHealthEvent(
            camera_id=cam.camera_id,
            state=cam.effective,
            previous=previous,
            reason=cam.reason,
            stale=cam.stale,
            availability=cam.availability,
            last_seen=_utc(cam.last_obs),
            provenance=_provenance(cam),
        ).model_dump(mode="json")

    def sampling(self, camera_id: str) -> dict | None:
        """The message's sampling block, else the registry's, else None (a 2 Hz stream)."""
        cam, reg = self.cams.get(camera_id), self.registry.get(camera_id)
        if cam and cam.sampling:
            return {k: cam.sampling[k] for k in ("mode", "expected_interval_s")}
        return (reg or {}).get("sampling")

    def stale_after(self, camera_id: str) -> float:
        sampling = self.sampling(camera_id)
        expected = sampling["expected_interval_s"] if sampling else 0.0
        return max(config.CAMERA_STALE_AFTER_S, config.CAMERA_STALE_K * expected)

    def known(self, camera_id: str) -> bool:
        return camera_id in self.registry or camera_id in self.cams

    def summary(self, camera_id: str) -> CameraSummary:
        return CameraSummary(**self._summary_fields(camera_id))

    def detail(self, camera_id: str) -> CameraDetail:
        cam = self.cams.get(camera_id)
        return CameraDetail(
            **self._summary_fields(camera_id), detections=cam.detections if cam else []
        )

    def summaries(
        self,
        state: set[str] | None = None,
        mode: str | None = None,
        mapped: bool | None = None,
        intersection: str | None = None,
        has_roi: bool | None = None,
    ) -> list[CameraSummary]:
        """Every registered or seen camera, sorted by id. Filters (all optional, combined):
        state (UNKNOWN = no message yet), mode (stream / snapshot; no sampling = stream),
        mapped (has an intersection), intersection id, has_roi."""
        out = []
        for cid in sorted({*self.registry, *self.cams}):
            s = self.summary(cid)
            if state is not None and (s.state or "UNKNOWN") not in state:
                continue
            if mode is not None and (s.sampling.mode if s.sampling else "stream") != mode:
                continue
            if mapped is not None and (s.intersection is not None) != mapped:
                continue
            if intersection is not None and (
                s.intersection is None or s.intersection.id != intersection
            ):
                continue
            if has_roi is not None and s.has_roi != has_roi:
                continue
            out.append(s)
        return out

    def _summary_fields(self, camera_id: str) -> dict:
        reg, cam = self.registry.get(camera_id), self.cams.get(camera_id)
        lanes = self._lanes(camera_id)
        now = self.clock()
        obs = None
        if cam and cam.observation:
            info = {lane.lane_id: lane for lane in lanes}
            readings = []
            for i, lane in enumerate(cam.observation["lanes"], start=1):
                static = info.get(lane["id"])
                readings.append(
                    {
                        **(
                            static.model_dump()
                            if static
                            else {
                                "index": i,
                                "lane_id": lane["id"],
                                "lane_map_id": None,
                                "approach": lane["approach"],
                                "direction": lane["direction"],
                                "description": "",
                            }
                        ),
                        **{k: lane[k] for k in ("count", "stopped", "queue_m", "queue_method")},
                        "by_class": lane["by_class"],
                    }
                )
            obs = {**cam.observation, "lanes": readings}
        if reg:
            estimate = not (reg["roi"] or {}).get("homography", False)
        else:
            methods = {lane["queue_method"] for lane in (obs or {}).get("lanes", [])}
            estimate = methods != {"homography"}
        return {
            "camera_id": camera_id,
            "display_name": reg["display_name"] if reg else camera_id,
            "has_roi": bool(lanes),
            "sampling": self.sampling(camera_id),
            "priority_tier": reg.get("priority_tier") if reg else None,
            "review": reg.get("review") if reg else None,
            "stale_after_s": round(self.stale_after(camera_id), 1),
            "registered": reg is not None,
            "location": reg["location"] if reg else None,
            "intersection": reg["intersection"] if reg else (cam.link if cam else None),
            "view_verified": bool(reg and reg["view_verified"]),
            "queue_is_estimate": estimate,
            "lanes": lanes,
            "provenance": _provenance(cam) if cam else None,
            "state": cam.effective if cam else None,
            "reported_state": cam.reported if cam else None,
            "fps": cam.fps if cam else None,
            "availability": cam.availability if cam else None,
            "stale": cam.stale if cam else True,
            "last_seen": _utc(cam.last_obs) if cam else None,
            "age_s": round(now - cam.last_obs, 1) if cam and cam.last_obs is not None else None,
            "observation": obs,
            "flow": (
                {"last_1min": cam.flow.get(60), "last_5min": cam.flow.get(300)}
                if cam and cam.flow
                else None
            ),
        }

    def _store_flow(self, cam: _Camera, flow: dict) -> None:
        """Keep the latest bin per window and a bounded history; a re-sent bin (same start)
        replaces the stored one instead of being counted twice."""
        w = int(flow["window_s"])
        bins = cam.flow_bins.setdefault(w, deque(maxlen=config.CAMERA_FLOW_BINS))
        if bins and bins[-1]["bin_start"] == flow["bin_start"]:
            bins[-1] = flow
        else:
            bins.append(flow)
        cam.flow[w] = flow

    def flows(self, camera_id: str, window_s: int, limit: int) -> list[CameraFlow]:
        """Stored count bins of one window (60 or 300 s), oldest first."""
        cam = self.cams.get(camera_id)
        rows = list(cam.flow_bins.get(window_s, ())) if cam else []
        return [CameraFlow(**r) for r in rows[-limit:]]

    def _lanes(self, camera_id: str) -> list[CameraLaneInfo]:
        reg = self.registry.get(camera_id)
        return [CameraLaneInfo(**lane) for lane in (reg["lanes"] if reg else [])]

    def history(self, camera_id: str, lane: str, limit: int) -> list[CameraHistoryPoint] | None:
        """1 Hz samples of one lane, oldest first; `lane` is a lane id or a 1-based index.
        None for an unknown lane."""
        cam = self.cams.get(camera_id)
        ids = [x.lane_id for x in self._lanes(camera_id)]
        if cam and cam.observation:
            ids += [x["id"] for x in cam.observation["lanes"] if x["id"] not in ids]
        if lane.isdigit():
            index = int(lane)
            lane = ids[index - 1] if 1 <= index <= len(ids) else ""
        if lane not in ids:
            return None
        rows = list(cam.history.get(lane, ())) if cam else []
        return [
            CameraHistoryPoint(ts=ts, count=count, stopped=stopped, queue_m=queue)
            for ts, count, stopped, queue in rows[-limit:]
        ]

    # ---- metrics -----------------------------------------------------------------------
    def metrics(self) -> dict:
        now = self.clock()
        ages = [now - c.last_obs for c in self.cams.values() if c.last_obs is not None]
        return {
            "registered": len(self.registry),
            "tracked": len(self.cams),
            "online": sum(c.group == "up" and not c.stale for c in self.cams.values()),
            "stale": sum(c.stale for c in self.cams.values()),
            "messages_received": self.received,
            "messages_rejected": sum(self.rejected.values()),
            "messages_duplicate": self.duplicates,
            "rejected_by_reason": {r: self.rejected[r] for r in REASONS},
            "max_observation_age_s": round(max(ages), 1) if ages else None,
        }

    def prometheus(self) -> dict[str, tuple[str, float]]:
        """name -> (metric type, value), merged into /prometheus."""
        m = self.metrics()
        out = {
            "camera_messages_received_total": ("counter", m["messages_received"]),
            "camera_messages_rejected_total": ("counter", m["messages_rejected"]),
            **{
                f"camera_messages_rejected_{reason}_total": ("counter", count)
                for reason, count in m["rejected_by_reason"].items()
            },
            "camera_messages_duplicate_total": ("counter", m["messages_duplicate"]),
            "cameras_tracked": ("gauge", m["tracked"]),
            "cameras_online": ("gauge", m["online"]),
            "cameras_stale": ("gauge", m["stale"]),
        }
        if m["max_observation_age_s"] is not None:
            out["camera_last_observation_age_seconds"] = ("gauge", m["max_observation_age_s"])
        return out


def _lane(lane) -> dict:
    """stopped / queue_m stay null when not estimable; by_class lists only the classes seen."""
    out = lane.model_dump(mode="json")
    out["by_class"] = {k: v for k, v in out["by_class"].items() if v is not None}
    return out


def _utc(ts: float | None) -> datetime | None:
    return None if ts is None else datetime.fromtimestamp(ts, timezone.utc)


def _provenance(cam: _Camera) -> dict | None:
    if cam.source is None:
        return None
    return {"source": cam.source, "synthetic": cam.synthetic, "label": LABELS[cam.source]}
