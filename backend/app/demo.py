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
from datetime import datetime, timezone

from . import config
from .hub import Hub
from .messages import build
from .registry import LIGHTS, PILOTS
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
    while True:
        tick = time.time()
        for iid in PILOTS:
            await feed(f"edge/{iid}/queue", queue_message(iid, tick - t0, phases[iid]))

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
