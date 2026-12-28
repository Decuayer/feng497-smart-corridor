"""Fake V2I gateway: one emergency trip with signed frames, or one attack.

    python -m testbench.fake_v2i --env-file ../.env --duration 90
    python -m testbench.fake_v2i --env-file ../.env --attack replay

A trip sends a signed frame every second while the vehicle passes the pilot intersections, and a
cancel at the end (also after Ctrl+C). Attacks send frames that the backend must reject:

  tampered     the content was changed after signing
  unknown-key  signed by a transponder the backend does not know
  stolen-id    signed with the key of another vehicle
  stale        a correctly signed frame that is 60 s old
  replay       the same valid frame twice; a cancel follows, because the first one counts
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import math
import signal
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from testbench.contracts import Light, build, check, pilots
from testbench.link import Link, environment

ATTACKS = ("tampered", "unknown-key", "stolen-id", "stale", "replay")
SOURCE = "fake-v2i"


def read_keys(spec: str) -> dict[str, bytes]:
    """V2I_KEYS = "vehicle_id:hex_key;..."."""
    keys = {}
    for entry in filter(None, (e.strip() for e in spec.split(";"))):
        vehicle, _, key = entry.rpartition(":")
        keys[vehicle] = bytes.fromhex(key)
    return keys


class Transponder:
    def __init__(self, vehicle_id: str, key: bytes, lights: dict[str, Light]) -> None:
        self.vehicle_id, self.key, self.lights = vehicle_id, key, lights
        self.route = list(lights)  # ASSUMPTION: registry order, the corridor order is still open
        self.request_id = str(uuid.uuid4())
        self._counter = 0
        self._sent = False

    def frame(self, progress: float = 0.0, cancel: bool = False, age_s: float = 0.0) -> bytes:
        """The bytes to sign. ``progress``: 0 = first intersection, 1 = last one."""
        self._counter = max(self._counter + 1, time.time_ns() // 1_000_000)
        at = min(max(progress, 0.0), 1.0) * (len(self.route) - 1)
        i = min(int(at), len(self.route) - 2)
        a, b = (self.lights[x].location for x in self.route[i : i + 2])
        issued = datetime.now(timezone.utc) - timedelta(seconds=age_s)
        kind = "cancel" if cancel else "update" if self._sent else "request"
        self._sent = True
        body = {
            "request_id": self.request_id,
            "vehicle_id": self.vehicle_id,
            "vehicle_type": "fire_truck" if self.vehicle_id.startswith("fire") else "ambulance",
            "request_type": kind,
            "priority": 1,
            "issued_at": issued.isoformat(timespec="milliseconds"),
            "counter": self._counter,
            "position": {k: round(a[k] + (b[k] - a[k]) * (at - i), 6) for k in ("lat", "lon")},
            "route_intersection_ids": [] if cancel else self.route[math.ceil(at) :],
        }
        check("v2i_frame", body)
        return json.dumps(body, separators=(",", ":")).encode()

    def message(self, frame: bytes, key: bytes | None = None, key_id: str | None = None) -> dict:
        signature = hmac.new(key or self.key, frame, hashlib.sha256).hexdigest()
        body: dict[str, Any] = {
            "frame": base64.b64encode(frame).decode(),
            "key_id": key_id or self.vehicle_id,
            "algorithm": "hmac_sha256",
            "signature": signature,
            "channel": "simulation",
        }
        return build("v2i_emergency_raw", body, SOURCE, self.request_id)


def attack(kind: str, t: Transponder, keys: dict[str, bytes]) -> list[dict]:
    """The messages of one attack, in order."""
    if kind == "tampered":
        msg = t.message(t.frame())
        changed = base64.b64decode(msg["payload"]["frame"]).replace(
            b'"priority":1', b'"priority":3'
        )
        msg["payload"]["frame"] = base64.b64encode(changed).decode()
        return [msg]
    if kind == "unknown-key":
        return [t.message(t.frame(), key=bytes(32), key_id="ambulance-unknown")]
    if kind == "stolen-id":
        thief = next(v for v in keys if v != t.vehicle_id)
        return [t.message(t.frame(), key=keys[thief], key_id=thief)]
    if kind == "stale":
        return [t.message(t.frame(age_s=60))]
    if kind == "replay":
        frame = t.frame()
        return [t.message(frame), t.message(frame), t.message(t.frame(cancel=True))]
    raise ValueError(f"unknown attack {kind!r}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--env-file", type=Path, help="file with the MQTT_* and V2I_KEYS settings")
    ap.add_argument("--vehicle", default="ambulance-sim-01", help="a vehicle id from V2I_KEYS")
    ap.add_argument("--duration", type=float, default=60, help="seconds for the whole corridor")
    ap.add_argument("--attack", choices=ATTACKS)
    args = ap.parse_args(argv)
    env = environment(args.env_file)
    keys = read_keys(env.get("V2I_KEYS", ""))
    if args.vehicle not in keys:
        ap.error(f"no key for {args.vehicle} in V2I_KEYS (python scripts/init_env.py)")
    if args.attack == "stolen-id" and len(keys) < 2:
        ap.error("stolen-id needs two vehicles in V2I_KEYS")
    if args.duration <= 0:
        ap.error("--duration must be above 0")

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    link = Link(env, "v2i").start()
    deadline = time.monotonic() + 10
    while not link.connected and time.monotonic() < deadline and not stop.is_set():
        time.sleep(0.05)
    if not link.connected:
        link.stop()
        raise SystemExit("no connection to the broker")

    def send(msg: dict) -> None:
        link.send("v2i/emergency/raw", msg).wait_for_publish(5)

    t = Transponder(args.vehicle, keys[args.vehicle], pilots())
    try:
        if args.attack:
            for msg in attack(args.attack, t, keys):
                send(msg)
            print(f"{args.attack} sent: see the dashboard's event log")
            return 0
        print(f"trip {t.request_id} of {args.vehicle}, {args.duration:.0f} s", flush=True)
        start = time.monotonic()
        while (passed := time.monotonic() - start) < args.duration and not stop.is_set():
            send(t.message(t.frame(passed / args.duration)))
            stop.wait(1.0)
        send(t.message(t.frame(1.0, cancel=True)))
        print("trip ended")
    finally:
        link.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
