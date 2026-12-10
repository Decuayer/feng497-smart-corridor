"""Built-in fake data generator (DEMO_MODE=true).

Lets you run the backend + dashboard with no Docker and no Mosquitto. It builds messages in the
same ``queue_telemetry`` / ``emergency_request`` shapes as the real producers, validates them
with the same models and feeds the same ingest path, so everything downstream behaves identically.
"""

import asyncio
import math
import random
import time
import uuid
from datetime import datetime, timezone

from .models import INTERSECTION_IDS, EmergencyRequest, QueueTelemetry
from .normalize import event_from_request
from .state import TrafficState
from .ws import WSManager

APPROACHES = ["north", "south", "east", "west"]
# ASSUMPTION: demo corridor order; the real order is TBD in intersections.yaml.
CORRIDOR = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"]
# ASSUMPTION: approximate positions inside the pilot bbox, for the demo ambulance only.
POSITIONS = {
    "alsancak_station": (38.4352, 27.1440),
    "lozan": (38.4318, 27.1405),
    "montro": (38.4290, 27.1380),
    "basmane": (38.4255, 27.1355),
    "cankaya": (38.4220, 27.1320),
    "konak_pier": (38.4190, 27.1290),
}


def now() -> datetime:
    return datetime.now(timezone.utc)


def queue_message(iid: str, t: float, phase: float) -> dict:
    """A schema-valid queue_telemetry payload (one lane per approach)."""
    lanes = []
    for arm in APPROACHES:
        base = 0.5 + 0.35 * math.sin(t / 40 + phase)
        base += 0.15 * (1 if arm in ("north", "south") else -1) * math.sin(t / 15)
        load = min(max(base + random.gauss(0, 0.05), 0.02), 1.0)
        lanes.append(
            {
                "lane_id": f"{iid}_{arm[0]}_1",
                "approach": arm,
                "queue_vehicles": int(load * 20 + random.randint(0, 2)),
                "queue_length_m": round(load * 80, 1),
                "occupancy": round(load, 3),
                "counts": {"car": int(load * 20), "bus": 1 if load > 0.6 else 0},
            }
        )
    return {
        "schema_version": "0.1.0",
        "message_id": str(uuid.uuid4()),
        "timestamp": now().isoformat(),
        "intersection_id": iid,
        "source_id": f"demo-{iid}",
        "inference_latency_ms": round(random.uniform(55, 95), 1),
        "emergency_vehicle_detected": False,
        "lanes": lanes,
    }


def emergency_message(request_id: str, step: int, cancel: bool = False) -> dict:
    here = CORRIDOR[min(step, len(CORRIDOR) - 1)]
    lat, lon = POSITIONS[here]
    return {
        "schema_version": "0.1.0",
        "request_id": request_id,
        "timestamp": now().isoformat(),
        "vehicle_id": "demo-ambulance-01",
        "vehicle_type": "ambulance",
        "request_type": "cancel" if cancel else ("request" if step == 0 else "update"),
        "priority": 1,
        "source": "simulation",
        "position": {"lat": lat, "lon": lon},
        "approaching_intersection_id": here,
        "route": {"intersection_ids": CORRIDOR[step:]},
        "auth": {"verified": True, "method": "simulation"},
    }


async def run_demo(state: TrafficState, ws: WSManager, rate: float = 1.0) -> None:
    t0 = time.time()
    phases = {iid: random.uniform(0, 6.28) for iid in INTERSECTION_IDS}
    amb_start: float | None = None  # when the current ambulance run began
    next_amb = t0 + 8  # first ambulance after 8 s
    request_id = str(uuid.uuid4())
    while True:
        tick = time.time()
        for iid in INTERSECTION_IDS:
            msg = QueueTelemetry.model_validate(queue_message(iid, tick - t0, phases[iid]))
            for reading in state.ingest(msg):
                await ws.broadcast("telemetry", reading)

        # An ambulance drives along CORRIDOR, passing one intersection every 6 s.
        if amb_start is None and tick >= next_amb:
            amb_start, request_id = tick, str(uuid.uuid4())
        if amb_start is not None:
            step = int((tick - amb_start) / 6)
            done = step >= len(CORRIDOR)
            req = EmergencyRequest.model_validate(emergency_message(request_id, step, cancel=done))
            if done:
                amb_start, next_amb = None, tick + 25
            ev = event_from_request(req)
            state.set_emergency(ev)
            await ws.broadcast("emergency", ev.model_dump(mode="json"))
        await asyncio.sleep(1.0 / rate)
