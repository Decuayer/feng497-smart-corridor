"""Built-in fake data generator (DEMO_MODE=true).

Lets you run the backend + dashboard with no Docker and no Mosquitto. It builds the same v0.2
messages as the real producers and feeds them to the same hub, so everything
downstream behaves identically.
"""

import asyncio
import json
import math
import random
import secrets
import time
import uuid
import zlib
from datetime import datetime, timezone

from . import config
from .hub import Hub
from .messages import build
from .registry import CAMERAS, LIGHTS, PILOTS
from .v2i import sign

# ASSUMPTION: demo corridor order = registry order; the real order is TBD in intersections.yaml.
CORRIDOR = list(PILOTS)
DEMO_VEHICLE = "demo-ambulance-01"


def queue_message(iid: str, t: float, phase: float) -> dict:
    """A schema-valid queue_telemetry message with the light's real lanes."""
    lanes = []
    for lane_id, approach in LIGHTS[iid]["lanes"].items():
        base = 0.5 + 0.35 * math.sin(t / 40 + phase)
        base += 0.15 * (1 if approach.startswith(("north", "south")) else -1) * math.sin(t / 15)
        load = min(max(base + random.gauss(0, 0.05), 0.02), 1.0)
        lanes.append(
            {
                "lane_id": lane_id,
                "approach": approach,
                "queue_vehicles": int(load * 20 + random.randint(0, 2)),
                "queue_length_m": round(load * 80, 1),
                "occupancy": round(load, 3),
                "counts": {"car": int(load * 20), "bus": 1 if load > 0.6 else 0},
            }
        )
    body = {
        "intersection_id": iid,
        "inference_latency_ms": round(random.uniform(55, 95), 1),
        "emergency_vehicle_detected": False,
        "lanes": lanes,
    }
    return build("queue_telemetry", body, source=f"demo-{iid}", synthetic=True)


# Classes YOLOv8n with COCO weights can see; the others are null ("not detectable"), never 0.
CAMERA_SUPPORTS = ["car", "bus", "light_commercial", "motorcycle"]
CAMERA_CYCLE_S = 90.0  # ASSUMPTION: demo signal cycle, red for the first half
# Demo camera outages, so the dashboard shows every state: per 300 s, 240 s ONLINE, then 30 s
# without observations (the backend flags STALE), then 30 s OFFLINE (health message).
CAMERA_OUTAGE_CYCLE_S, CAMERA_STALL_AT_S, CAMERA_OFFLINE_AT_S = 300.0, 240.0, 270.0


def camera_demo_phase(t: float, outages: bool | None = None) -> str:
    """online, stall (silent: no observation, no health) or offline, at t s into the demo.

    Always online when outages are off (DEMO_CAMERA_OUTAGES=false, for presentations).
    """
    if not (config.DEMO_CAMERA_OUTAGES if outages is None else outages):
        return "online"
    t %= CAMERA_OUTAGE_CYCLE_S
    return "online" if t < CAMERA_STALL_AT_S else "stall" if t < CAMERA_OFFLINE_AT_S else "offline"


def _camera_part(camera: dict) -> dict:
    return {
        "source": "synthetic",
        "camera_id": camera["camera_id"],
        "camera_ids": [camera["camera_id"]],
        "intersection": camera["intersection"],
    }


def demo_fleet(limit: int | None = None) -> list[dict]:
    """The registry cameras the demo animates, most important first (DEMO_CAMERA_FLEET; 0 =
    all). All SYNTHETIC: names and positions are real, every number is made up."""
    limit = config.DEMO_CAMERA_FLEET if limit is None else limit
    # a camera without a picture stays without data, also in the demo
    cams = [c for c in CAMERAS.values()
            if (c.get("review") or {}).get("verdict") != "offline_at_source"]  # fmt: skip
    cams = sorted(cams, key=lambda c: (c.get("priority_tier", 3), c["camera_id"]))
    return cams[:limit] if limit > 0 else cams


def demo_mode(camera: dict) -> str:
    return (camera.get("sampling") or {}).get("mode", "stream")


def demo_silent(camera: dict) -> bool:
    """About one in ten snapshot cameras never sends a picture (shown OFFLINE), as in the real
    fleet where some IZUM channels are switched off. Deterministic per camera id."""
    return demo_mode(camera) == "snapshot" and zlib.crc32(camera["camera_id"].encode()) % 10 == 0


def demo_due(camera: dict, second: int, every: float | None = None) -> bool:
    """Stream cameras send every second; snapshot cameras once per DEMO_SNAPSHOT_INTERVAL_S,
    spread over the interval so the fleet does not refresh all at once."""
    if demo_mode(camera) == "stream":
        return True
    every = max(1, round(config.DEMO_SNAPSHOT_INTERVAL_S if every is None else every))
    return (second + zlib.crc32(camera["camera_id"].encode())) % every == 0


def demo_sampling(camera: dict) -> dict:
    if demo_mode(camera) == "stream":
        return {"mode": "stream", "expected_interval_s": 1.0}
    every = max(1.0, float(round(config.DEMO_SNAPSHOT_INTERVAL_S)))
    return {"mode": "snapshot", "expected_interval_s": every, "burst_frames": 3}


def camera_message(camera: dict, t: float) -> dict:
    """A schema-valid, synthetic camera_observation with the camera's registry lanes: queues
    build up on red and discharge on green. Cameras without lanes get whole-picture counts."""
    phase = (t % CAMERA_CYCLE_S) / CAMERA_CYCLE_S
    red = phase < 0.5
    fill = phase * 2 if red else max(0.0, 1 - (phase - 0.5) * 4)
    lanes, total = [], 0
    for i, lane in enumerate(camera["lanes"]):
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
    now = datetime.now(timezone.utc)
    counts = {c: 0 for c in CAMERA_SUPPORTS} | {"ambulance": None, "fire_truck": None}
    counts["car"] = total + random.randint(2, 6)  # the whole picture, outside the lanes too
    if not camera["lanes"]:
        counts["car"] = random.randint(0, 3) + round(fill * random.randint(4, 14))
        counts["bus"] = random.choice((0, 0, 0, 1))
    detections = [
        {"cls": "car", "conf": round(random.uniform(0.4, 0.95), 2), "xyxy": _box()}
        for _ in range(min(counts["car"], 20))
    ]
    body = _camera_part(camera) | {
        "frame_captured_at": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "frame_age_ms": random.randint(15, 60),
        "health": {"state": "ONLINE", "fps": 12.0, "availability": 1.0},
        "counts_by_class": counts,
        "stopped": sum(x["stopped"] for x in lanes) if lanes else round(fill * counts["car"]),
        "detections": detections,
        "lanes": lanes,
        "model": {
            "name": "demo",
            "weights_hash": None,
            "supports": CAMERA_SUPPORTS,
            "device": "cpu",
            "imgsz": 640,
            "conf": 0.25,
        },
        "timing": {"inference_ms": round(random.uniform(12, 30), 1)},
        "sampling": demo_sampling(camera),
    }
    return build("camera_observation", body, source="demo-camera", synthetic=True)


def camera_health_message(camera: dict, state: str, previous: str) -> dict:
    body = _camera_part(camera) | {
        "state": state,
        "previous": previous,
        "reason": "demo",
        "availability": 0.0 if state == "OFFLINE" and demo_silent(camera) else 1.0,
        "frame_age_s": None,
        "sampling": demo_sampling(camera),
    }
    return build("camera_health", body, source="demo-camera", synthetic=True)


def _box() -> list[float]:
    x, y = random.uniform(0, 720), random.uniform(0, 420)
    return [round(x, 1), round(y, 1), round(x + 60, 1), round(y + 45, 1)]


async def _demo_cameras(feed, t: float, before: str) -> None:
    """One second of the demo cameras: observations while online, health on (re)connection."""
    phase = camera_demo_phase(t)
    for cam in demo_fleet():
        if demo_silent(cam):
            continue
        health = f"edge/cameras/{cam['camera_id']}/health"
        if phase == "offline" and before != "offline":
            await feed(health, camera_health_message(cam, "OFFLINE", "ONLINE"))
        if phase == "online" and before == "offline":
            await feed(health, camera_health_message(cam, "ONLINE", "OFFLINE"))
        if phase == "online" and (before == "offline" or demo_due(cam, int(t))):
            await feed(f"edge/cameras/{cam['camera_id']}/observation", camera_message(cam, t))


def emergency_message(request_id: str, step: int, counter: int, key: bytes, cancel=False) -> dict:
    """A signed raw frame, as the V2I gateway forwards it."""
    here = CORRIDOR[min(step, len(CORRIDOR) - 1)]
    frame = {
        "request_id": request_id,
        "vehicle_id": DEMO_VEHICLE,
        "vehicle_type": "ambulance",
        "request_type": "cancel" if cancel else ("request" if step == 0 else "update"),
        "priority": 1,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "counter": counter,
        "position": LIGHTS[here]["location"],
        "route_intersection_ids": CORRIDOR[step:],
    }
    body = {**sign(frame, key), "key_id": DEMO_VEHICLE, "channel": "simulation"}
    return build(
        "v2i_emergency_raw", body, source="demo", correlation_id=request_id, synthetic=True
    )


async def run_demo(hub: Hub, rate: float = 1.0) -> None:
    async def feed(topic: str, msg: dict) -> None:
        await hub.handle(f"{config.MQTT_TOPIC_PREFIX}/{topic}", json.dumps(msg).encode())

    key = secrets.token_bytes(32)  # exists only in this process
    hub.verifier.keys[DEMO_VEHICLE] = key
    counter = 0
    t0 = time.time()
    phases = {iid: random.uniform(0, 6.28) for iid in PILOTS}
    amb_start: float | None = None  # when the current ambulance run began
    next_amb = t0 + 8  # first ambulance after 8 s
    request_id = str(uuid.uuid4())
    for cam in demo_fleet():  # synthetic cameras: shown, never used for control
        topic = f"edge/cameras/{cam['camera_id']}/health"
        if demo_silent(cam):
            await feed(topic, camera_health_message(cam, "OFFLINE", "STARTING"))
        else:
            await feed(topic, camera_health_message(cam, "ONLINE", "STARTING"))
            await feed(f"edge/cameras/{cam['camera_id']}/observation", camera_message(cam, 0.0))
    cam_phase = "online"
    while True:
        tick = time.time()
        for iid in PILOTS:
            await feed(f"edge/{iid}/queue", queue_message(iid, tick - t0, phases[iid]))
        await _demo_cameras(feed, tick - t0, cam_phase)
        cam_phase = camera_demo_phase(tick - t0)

        # An ambulance drives along CORRIDOR, passing one intersection every 6 s.
        if amb_start is None and tick >= next_amb:
            amb_start, request_id = tick, str(uuid.uuid4())
        if amb_start is not None:
            step = int((tick - amb_start) / 6)
            done = step >= len(CORRIDOR)
            counter += 1
            await feed(
                "v2i/emergency/raw", emergency_message(request_id, step, counter, key, done)
            )  # fmt: skip
            if done:
                amb_start, next_amb = None, tick + 25
        await asyncio.sleep(1.0 / rate)
