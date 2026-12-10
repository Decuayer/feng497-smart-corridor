"""The backend's own models: the per-approach view that the dashboard consumes over REST and
WebSocket, and the routing API. MQTT messages use the generated models in ``contracts/``.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# ---- backend view served to the dashboard ---------------------------------------------------
class Reading(BaseModel):
    """One approach of one intersection (lanes of the same approach are aggregated)."""

    ts: datetime
    intersection_id: str
    approach: str  # N, NE, E, ... ; N2 = a second arm on the north side
    queue_length_m: float = Field(ge=0)
    occupancy_pct: float = Field(ge=0, le=100)
    vehicle_counts: dict[str, int] = {}  # car, light_commercial, bus, ambulance, fire_truck
    inference_ms: float | None = None


class EmergencyEvent(BaseModel):
    ts: datetime
    request_id: str | None = None
    vehicle_id: str
    kind: Literal["ambulance", "fire"] = "ambulance"
    lat: float | None = None
    lon: float | None = None
    next_intersections: list[str] = []  # ordered, nearest first
    active: bool = True


class Link(BaseModel):
    id: str
    t0_s: float = Field(gt=0, description="free-flow travel time (s)")
    capacity_vph: float = Field(gt=0)
    volume_vph: float = Field(0, ge=0)


class RouteCandidate(BaseModel):
    id: str
    link_ids: list[str] = Field(min_length=1)


class RouteRequest(BaseModel):
    routes: list[RouteCandidate] = Field(min_length=1)
    demand_vph: float | None = Field(
        None, gt=0, description="if set, also return a balanced split of this demand"
    )
    increments: int = Field(20, ge=1, le=500)
