#!/usr/bin/env python3
"""Fake IZUM camera: publish SYNTHETIC camera_observation and camera_health (dev/bench only).

    python fake_camera.py --host localhost --rate 2
    python fake_camera.py --outage-every 120 --outage-s 15   # a simulated outage now and then
    python fake_camera.py --fleet 60 --snapshot-every 20     # a synthetic camera fleet
    python fake_camera.py --recorded DIR/A.replay.json,B.replay.json   # these cameras replay

A recording (edge: corridor_edge.flow.publish) holds only numbers: vehicles present and stopped
per lane and second, counted in real pictures. It is sent as `recorded_izum` with the original
time in `recorded_at`, runs in real time and starts again at its end. It carries no `flow` block,
so it never changes the demand of the simulation.

Camera fleet (docs/decisions/0007-camera-fleet.md): every registry camera is simulated in its
registry sampling mode. Stream cameras send --rate observations per second over their own MQTT
connection (with a last will); snapshot cameras send one observation (a 3-picture burst) every
--snapshot-every seconds, spread out, over one shared connection (ASSUMPTION: no last will per
snapshot camera; the backend flags them STALE when the simulator stops).

Messages follow shared/contracts v0.2 (DRAFT) with envelope `synthetic: true` and payload
`source: synthetic`, for the cameras of the registry (registry/cameras.json, via the generated
app/contracts/registry.json) and their ROI lanes. Queues build up on red and discharge on green.
Observability only: the backend shows them, nothing uses them for control. Never contacts a real
camera. Config comes from MQTT_* environment variables (root .env.example); flags override them.
"""

import argparse
import json
import os
import random
import signal
import time
import uuid
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import paho.mqtt.client as mqtt  # installed with aiomqtt

# Next to this folder in the repo, in the working directory in the Docker image.
_REGISTRY = Path("app/contracts/registry.json")
_PATHS = (Path(__file__).resolve().parents[1] / _REGISTRY, _REGISTRY)
CAMERAS = {
    c["camera_id"]: c
    for c in json.loads(next(p for p in _PATHS if p.exists()).read_text("utf-8"))["cameras"]
}
SUPPORTS = ["car", "bus", "light_commercial", "motorcycle"]  # null for ambulance, fire_truck
CYCLE_S = 90.0  # ASSUMPTION: signal cycle of the fake junction, red for the first half


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def envelope(type_: str, payload: dict) -> dict:
    synthetic = payload["source"] == "synthetic"
    message_id = str(uuid.uuid4())
    return {
        "message_id": message_id,
        "schema_version": "0.2.0",
        "type": type_,
        "source": "fake-camera",
        "timestamp": now_iso(),
        "correlation_id": message_id,
        "synthetic": synthetic,
        "payload": payload,
    }


def camera_part(cam: dict) -> dict:
    return {
        "source": "recorded_izum" if cam.get("recording") else "synthetic",
        "camera_id": cam["camera_id"],
        "camera_ids": [cam["camera_id"]],
        "intersection": cam["intersection"],
    }


def _fps(sampling: dict | None) -> float:
    if sampling and sampling.get("mode") == "snapshot":
        return round(3 / max(float(sampling["expected_interval_s"]), 1.0), 3)
    return 12.0


def observation(cam: dict, t: float, sampling: dict | None = None) -> dict:
    phase = (t % CYCLE_S) / CYCLE_S
    red = phase < 0.5
    fill = phase * 2 if red else max(0.0, 1 - (phase - 0.5) * 4)
    lanes, total = [], 0
    for i, lane in enumerate(cam.get("lanes", [])):
        stopped = max(0, round(fill * (4 + 2 * i) + random.gauss(0, 0.4)))
        count = stopped + random.randint(0, 1 if red else 3)
        total += count
        lanes.append(
            {
                "id": lane["lane_id"],
                "approach": lane["approach"],
                "direction": lane["direction"],
                "count": count,
                "by_class": {"car": count} if count else {},
                "stopped": stopped,
                "queue_m": round(stopped * 7.5, 1),
                "queue_method": "count_x_spacing",
            }
        )
    counts = {c: 0 for c in SUPPORTS} | {"ambulance": None, "fire_truck": None}
    counts["car"] = total + random.randint(2, 6)
    if not lanes:  # no ROI: whole-picture counts only
        counts["car"] = random.randint(0, 3) + round(fill * random.randint(4, 14))
    detections = []
    for _ in range(min(counts["car"], 20)):
        x, y = random.uniform(0, 720), random.uniform(0, 420)
        box = [round(x, 1), round(y, 1), round(x + 60, 1), round(y + 45, 1)]
        detections.append({"cls": "car", "conf": round(random.uniform(0.4, 0.95), 2), "xyxy": box})
    body = camera_part(cam) | {
        "frame_captured_at": now_iso(),
        "frame_age_ms": random.randint(15, 60),
        # pictures per second as the edge measures them: a snapshot camera sends a 3-picture burst
        # every expected_interval_s, not a 12 fps stream (gap G18)
        "health": {"state": "ONLINE", "fps": _fps(sampling), "availability": 1.0},
        "counts_by_class": counts,
        "stopped": sum(x["stopped"] for x in lanes) if lanes else round(fill * counts["car"]),
        "detections": detections,
        "lanes": lanes,
        "model": {
            "name": "fake",
            "weights_hash": None,
            "supports": SUPPORTS,
            "device": "cpu",
            "imgsz": 640,
            "conf": 0.25,
        },
        "timing": {"inference_ms": round(random.uniform(12, 30), 1)},
    }
    if sampling:
        body["sampling"] = sampling
    return envelope("camera_observation", body)


def recorded_observation(cam: dict, t: float, sampling: dict | None = None) -> dict:
    rec = cam["recording"]
    rows = rec["seconds"]
    second = int(t) % (rows[-1][0] + 1)  # from the start again at the end
    _, classes, present = max((r for r in rows if r[0] <= second), key=lambda r: r[0])
    lanes = []
    for lane in cam.get("lanes", []):
        count, stopped = present.get(lane["lane_id"], [0, 0])
        lanes.append(
            {
                "id": lane["lane_id"],
                "approach": lane["approach"],
                "direction": lane["direction"],
                "count": count,
                "by_class": {},  # not in the recording
                "stopped": stopped,
                "queue_m": round(stopped * 7.5, 1),
                "queue_method": "count_x_spacing",
            }
        )
    start = datetime.fromisoformat(rec["start"].replace("Z", "+00:00"))
    taken = (start + timedelta(seconds=second)).isoformat().replace("+00:00", "Z")
    counts = {c: classes.get(c, 0) for c in SUPPORTS} | {"ambulance": None, "fire_truck": None}
    body = camera_part(cam) | {
        "frame_captured_at": now_iso(),
        "recorded_at": taken,
        "frame_age_ms": 0,
        "health": {"state": "ONLINE", "fps": 1.0, "availability": 1.0},
        "counts_by_class": counts,
        "stopped": sum(stopped for _, stopped in present.values()),
        "detections": [],
        "lanes": lanes,
        "model": {
            "name": "recording",
            "weights_hash": None,
            "supports": SUPPORTS,
            "device": "none",
            "imgsz": 640,
            "conf": 0.25,
        },
        "timing": {"inference_ms": 0.0},
    }
    if sampling:
        body["sampling"] = sampling
    return envelope("camera_observation", body)


def load_recordings(names: str) -> list[dict]:
    """ "dir/a.replay.json,b.replay.json": later names without a folder lie next to the first."""
    paths = [Path(n.strip()) for n in names.split(",") if n.strip()]
    return [
        json.loads((p if p.exists() else paths[0].parent / p.name).read_text("utf-8"))
        for p in paths
    ]


def health(
    cam: dict, state: str, previous: str, reason: str | None, sampling: dict | None = None
) -> dict:
    body = camera_part(cam) | {
        "state": state,
        "previous": previous,
        "reason": reason,
        "availability": 1.0,
        "frame_age_s": None,
    }
    if sampling:
        body["sampling"] = sampling
    return envelope("camera_health", body)


def mode_of(cam: dict) -> str:
    return (cam.get("sampling") or {}).get("mode", "stream")


def sampling_of(cam: dict, rate: float, every: float) -> dict:
    if mode_of(cam) == "stream":
        return {"mode": "stream", "expected_interval_s": round(1.0 / rate, 3)}
    return {"mode": "snapshot", "expected_interval_s": every, "burst_frames": 3}


def fleet(limit: int) -> list[str]:
    """Registry camera ids, most important first (priority tier, then id); 0 = all."""
    # a camera without a picture stays without data, also in the demo
    ids = [i for i, c in CAMERAS.items()
           if (c.get("review") or {}).get("verdict") != "offline_at_source"]  # fmt: skip
    ids = sorted(ids, key=lambda c: (CAMERAS[c].get("priority_tier", 3), c))
    return ids[:limit] if limit > 0 else ids


def due(camera_id: str, second: int, every: float) -> bool:
    """A snapshot camera's turn: once per `every` s, spread over the interval by id."""
    every = max(1, round(every))
    return (second + zlib.crc32(camera_id.encode())) % every == 0


def make_client(client_id: str, args: argparse.Namespace) -> mqtt.Client:
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id[:64])
    if os.getenv("MQTT_USERNAME"):
        c.username_pw_set(os.getenv("MQTT_USERNAME"), os.getenv("MQTT_PASSWORD") or None)
    if os.getenv("MQTT_USE_TLS", "false").lower() == "true":
        c.tls_set(ca_certs=os.getenv("MQTT_CA_FILE") or None)
    return c


class FakeCamera:
    """One camera: its own MQTT connection and last will (health OFFLINE, retained)."""

    def __init__(
        self, cam: dict, args: argparse.Namespace, shared: mqtt.Client | None = None
    ) -> None:
        self.cam, self.prefix = cam, args.prefix.strip("/")
        self.topic = f"{self.prefix}/edge/cameras/{cam['camera_id']}"
        self.state = "STARTING"
        self.sampling = sampling_of(cam, args.rate, args.snapshot_every)
        self.own = shared is None
        self.sent_second: int | None = None
        if shared is not None:  # a snapshot camera on the fleet connection
            self.client = shared
            self.set_state("ONLINE", "startup")
            return
        c = make_client(f"fake-camera-{cam['camera_id']}-{uuid.uuid4().hex[:6]}", args)
        will = json.dumps(health(cam, "OFFLINE", "ONLINE", "last_will", self.sampling))
        c.will_set(f"{self.topic}/health", will, qos=1, retain=True)
        c.on_connect = self._on_connect
        c.connect(args.host, args.port)
        c.loop_start()
        self.client = c

    def _on_connect(self, _client, _userdata, _flags, reason, _props) -> None:
        if reason.is_failure:  # e.g. wrong MQTT_USERNAME / MQTT_PASSWORD
            print(f"broker refused the connection: {reason}", flush=True)
        else:
            self.set_state("ONLINE", "startup")

    def set_state(self, state: str, reason: str | None) -> None:
        if state == self.state:
            return
        msg = json.dumps(health(self.cam, state, self.state, reason, self.sampling))
        self.client.publish(f"{self.topic}/health", msg, qos=1, retain=True)
        self.state = state
        print(f"{self.cam['camera_id']}: {state} ({reason})", flush=True)

    def observe(self, t: float) -> None:
        make = recorded_observation if self.cam.get("recording") else observation
        msg = json.dumps(make(self.cam, t, self.sampling))
        self.client.publish(f"{self.topic}/observation", msg, qos=0)

    def stop(self) -> None:
        self.set_state("OFFLINE", "shutdown")
        time.sleep(0.05)
        if self.own:
            self.client.disconnect()
            self.client.loop_stop()


def in_outage(t: float, every: float, length: float) -> bool:
    """A simulated outage of `length` s at the end of every `every` s (none if every is 0)."""
    return every > 0 and t % every >= every - length


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.getenv("MQTT_HOST", "localhost"))
    ap.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    ap.add_argument("--prefix", default=os.getenv("MQTT_TOPIC_PREFIX", "izmir/corridor/v1"))
    ap.add_argument("--rate", type=float, default=2.0, help="observations per camera per second")
    ap.add_argument("--cameras", nargs="*", default=None, help="registry camera ids")
    ap.add_argument(
        "--fleet", type=int, default=0, help="without --cameras: the first N cameras, 0 = all"
    )
    ap.add_argument(
        "--snapshot-every", type=float, default=30.0, help="s between two snapshot visits"
    )
    ap.add_argument("--outage-every", type=float, default=120.0, help="0 = never")
    ap.add_argument("--outage-s", type=float, default=15.0)
    ap.add_argument("--recorded", default="", help="replay files, comma-separated; empty = none")
    args = ap.parse_args()
    for rec in load_recordings(args.recorded):
        CAMERAS[rec["camera_id"]]["recording"] = rec
        print(f"{rec['camera_id']}: RECORDED, session {rec['session']}", flush=True)
    args.cameras = args.cameras if args.cameras is not None else fleet(args.fleet)
    if args.rate <= 0 or args.snapshot_every < 1:
        raise SystemExit("--rate must be positive and --snapshot-every at least 1")
    if unknown := set(args.cameras) - set(CAMERAS):
        raise SystemExit(f"not in the camera registry: {sorted(unknown)}")
    if args.outage_every and not 0 < args.outage_s < args.outage_every:
        raise SystemExit("--outage-s must be between 0 and --outage-every")

    # `docker stop` sends SIGTERM: stop like Ctrl-C, with a clean OFFLINE (shutdown).
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
    snapshots = [cid for cid in args.cameras if mode_of(CAMERAS[cid]) == "snapshot"]
    shared = None
    if snapshots:
        shared = make_client(f"fake-camera-fleet-{uuid.uuid4().hex[:6]}", args)
        shared.connect(args.host, args.port)
        shared.loop_start()
    cameras = [
        FakeCamera(CAMERAS[cid], args, shared if cid in snapshots else None) for cid in args.cameras
    ]
    t0 = time.time()
    print(f"publishing SYNTHETIC cameras {args.cameras} to {args.host}:{args.port}", flush=True)
    try:
        while True:
            t = time.time() - t0
            down = in_outage(t, args.outage_every, args.outage_s)
            for cam in cameras:
                if down and not cam.cam.get("recording"):
                    cam.set_state("OFFLINE", "simulated_outage")
                    continue
                if cam.state != "STARTING":
                    cam.set_state("ONLINE", "simulated_recovery")
                if cam.own:
                    cam.observe(t)
                elif due(cam.cam["camera_id"], int(t), args.snapshot_every) and (
                    cam.sent_second != int(t)  # the loop runs at --rate: once per due second
                ):
                    cam.sent_second = int(t)
                    cam.observe(t)
            time.sleep(1.0 / args.rate)
    except KeyboardInterrupt:
        pass
    finally:
        for cam in cameras:
            cam.stop()
        if shared is not None:
            shared.disconnect()
            shared.loop_stop()


if __name__ == "__main__":
    main()
