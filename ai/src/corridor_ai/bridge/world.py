"""The simulated outside world: cameras and transponders that see SUMO.

They publish with their own broker accounts (``edge``, ``v2i``), exactly like the devices they
stand in for, so the AI and the dashboard see the same traffic and an emergency takes the real
path: signed frame -> backend -> verified request -> AI.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from corridor_ai.bridge.messages import Light
from corridor_ai.emergency.intake import VTYPE_TO_VEHICLE_TYPE

if TYPE_CHECKING:
    from corridor_ai.sim.core import CorridorSim

VEHICLE_LENGTH_M = 7.5  # ASSUMPTION: queued vehicle including the gap
SUMO_TYPE = {v: k for k, v in VTYPE_TO_VEHICLE_TYPE.items()}
_CLASS = {"bus": "bus", "coach": "bus", "delivery": "light_commercial", "truck": "light_commercial"}


def camera_payload(sim: CorridorSim, light: Light) -> dict[str, Any]:
    """queue_telemetry of one intersection, as an ideal camera would report it."""
    lane_api, vehicle_api = sim.api.lane, sim.api.vehicle
    lanes = []
    for ln in light.lanes:
        halted = sim.lane_halting(ln.sumo_lane)
        counts: dict[str, int] = {}
        for vid in lane_api.getLastStepVehicleIDs(ln.sumo_lane):
            kind = VTYPE_TO_VEHICLE_TYPE.get(vehicle_api.getTypeID(vid))
            kind = kind or _CLASS.get(vehicle_api.getVehicleClass(vid), "car")
            counts[kind] = counts.get(kind, 0) + 1
        length = min(halted * VEHICLE_LENGTH_M, float(lane_api.getLength(ln.sumo_lane)))
        lanes.append(
            {
                "lane_id": ln.lane_id,
                "approach": ln.approach,
                "queue_vehicles": halted,
                "queue_length_m": round(length, 1),
                "stopped_vehicles": halted,
                "occupancy": round(min(max(sim.lane_occupancy(ln.sumo_lane), 0.0), 1.0), 3),
                "waiting_time_s": round(sim.lane_waiting(ln.sumo_lane), 1),
                "counts": counts,
            }
        )
    return {"intersection_id": light.id, "model": {"name": "sumo-camera"}, "lanes": lanes}


def insert_vehicle(sim: CorridorSim, vehicle_id: str, vehicle_type: str) -> None:
    """Let an emergency vehicle start on the corridor route now (route and types come from
    ``write_ev_routes``). SUMO inserts it as soon as there is room."""
    sim.api.vehicle.add(
        vehicle_id,
        "ev_corridor",
        typeID=SUMO_TYPE[vehicle_type],
        departLane="best",
        departSpeed="max",
    )


class Transponders:
    """On-board units of SUMO's emergency vehicles.

    Each trip borrows a vehicle id that has a key in V2I_KEYS. A vehicle without a free id sends
    nothing and gets no priority.
    """

    def __init__(self, keys: dict[str, bytes], lights: dict[str, Light]) -> None:
        self.keys, self.lights = keys, lights
        self.trips: dict[str, dict[str, Any]] = {}  # SUMO vehicle -> trip
        # Trips of real (or fake) transponders outside: request id -> SUMO vehicle that plays them.
        self.external: dict[str, str] = {}
        self._counter = 0

    @staticmethod
    def parse_keys(spec: str) -> dict[str, bytes]:
        out = {}
        for entry in filter(None, (e.strip() for e in spec.split(";"))):
            vehicle, _, key = entry.rpartition(":")
            out[vehicle] = bytes.fromhex(key)
        return out

    def reset(self) -> None:
        self.trips.clear()
        self.external.clear()

    def sumo_vehicle(self, request_id: str) -> str | None:
        own = (v for v, t in self.trips.items() if t["request_id"] == request_id)
        return next(own, self.external.get(request_id))

    def collect(self, sim: CorridorSim) -> list[tuple[str, dict[str, Any]]]:
        """(request id, v2i_emergency_raw payload) for the second that was just simulated."""
        api, out = sim.api, []
        for vid in api.simulation.getDepartedIDList():
            if vid in self.external.values():
                continue  # it has a transponder outside
            kind = VTYPE_TO_VEHICLE_TYPE.get(api.vehicle.getTypeID(vid))
            busy = {t["vehicle_id"] for t in self.trips.values()}
            prefix = "fire" if kind == "fire_truck" else "ambulance"
            free = [k for k in self.keys if k.startswith(prefix) and k not in busy]
            if kind and free:
                self.trips[vid] = {
                    "request_id": str(uuid.uuid4()),
                    "vehicle_id": free[0],
                    "vehicle_type": kind,
                    "sent": False,
                }
        present = set(api.vehicle.getIDList()) if self.trips else set()
        for vid, trip in list(self.trips.items()):
            if vid in present:
                kind = "update" if trip["sent"] else "request"
                out.append((trip["request_id"], self._frame(trip, kind, self._motion(sim, vid))))
                trip["sent"] = True
            else:
                out.append((trip["request_id"], self._frame(trip, "cancel", {})))
                del self.trips[vid]
        return out

    def _motion(self, sim: CorridorSim, vid: str) -> dict[str, Any]:
        api = sim.api
        lon, lat = api.simulation.convertGeo(*api.vehicle.getPosition(vid))
        upcoming = [
            self.lights[t[0]].id for t in api.vehicle.getNextTLS(vid) if t[0] in self.lights
        ]
        return {
            "position": {"lat": round(lat, 6), "lon": round(lon, 6)},
            "speed_mps": round(max(float(api.vehicle.getSpeed(vid)), 0.0), 2),
            "heading_deg": round(float(api.vehicle.getAngle(vid)) % 360, 1) % 360,
            "route_intersection_ids": list(dict.fromkeys(upcoming)),
        }

    def _frame(self, trip: dict[str, Any], kind: str, motion: dict[str, Any]) -> dict[str, Any]:
        # Strictly increasing, also across restarts and faster than real time.
        self._counter = max(self._counter + 1, time.time_ns() // 1_000_000)
        frame = {
            "request_id": trip["request_id"],
            "vehicle_id": trip["vehicle_id"],
            "vehicle_type": trip["vehicle_type"],
            "request_type": kind,
            "priority": 1,
            "issued_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "counter": self._counter,
            **motion,
        }
        raw = json.dumps(frame, separators=(",", ":")).encode()
        key = self.keys[trip["vehicle_id"]]
        return {
            "frame": base64.b64encode(raw).decode(),
            "key_id": trip["vehicle_id"],
            "algorithm": "hmac_sha256",
            "signature": hmac.new(key, raw, hashlib.sha256).hexdigest(),
            "channel": "simulation",
        }
