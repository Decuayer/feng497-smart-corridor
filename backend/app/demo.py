"""Built-in fake data generator (DEMO_MODE=true).

Lets you run the backend + dashboard with no Docker and no Mosquitto. It builds the same v0.2
messages as the real producers and feeds them to the MQTT message handler, so everything
downstream behaves identically.
"""

import asyncio
import json
import math
import random
import time
import uuid

from . import config
from .messages import build
from .registry import LIGHTS, PILOTS
from .state import TrafficState
from .ws import WSManager

# ASSUMPTION: demo corridor order = registry order; the real order is TBD in intersections.yaml.
CORRIDOR = list(PILOTS)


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


def emergency_message(request_id: str, step: int, cancel: bool = False) -> dict:
    here = CORRIDOR[min(step, len(CORRIDOR) - 1)]
    body = {
        "request_id": request_id,
        "vehicle_id": "demo-ambulance-01",
        "vehicle_type": "ambulance",
        "request_type": "cancel" if cancel else ("request" if step == 0 else "update"),
        "priority": 1,
        "channel": "simulation",
        "position": LIGHTS[here]["location"],
        "approaching_intersection_id": here,
        "route_intersection_ids": CORRIDOR[step:],
        "auth": {"verified": True, "method": "operator", "verified_by": "demo"},
    }
    return build(
        "emergency_request", body, source="demo", correlation_id=request_id, synthetic=True
    )


async def run_demo(state: TrafficState, ws: WSManager, rate: float = 1.0) -> None:
    from mqtt.consumer import handle_message  # here: the consumer imports this package

    async def feed(topic: str, msg: dict) -> None:
        payload = json.dumps(msg).encode()
        await handle_message(f"{config.MQTT_TOPIC_PREFIX}/{topic}", payload, state, ws)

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
            await feed("emergency/request", emergency_message(request_id, step, cancel=done))
            if done:
                amb_start, next_amb = None, tick + 25
        await asyncio.sleep(1.0 / rate)
