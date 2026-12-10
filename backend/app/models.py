"""Pydantic models.

Inbound models mirror the DRAFT JSON Schemas in ``shared/contracts/schemas/``
(``queue_telemetry``, ``emergency_request``). The ``Reading`` / ``EmergencyEvent`` models are
the backend's own per-approach view that the dashboard consumes over REST/WebSocket.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Keep in sync with shared/contracts/intersections.yaml (scripts/validate_contracts.py).
IntersectionId = Literal["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"]
INTERSECTION_IDS: tuple[str, ...] = (
    "alsancak_station",
    "lozan",
    "montro",
    "basmane",
    "cankaya",
    "konak_pier",
)


# ---- contract: queue_telemetry -------------------------------------------------------
class LaneCounts(BaseModel):
    model_config = ConfigDict(extra="ignore")
    car: int = Field(0, ge=0)
    light_commercial: int = Field(0, ge=0)
    bus: int = Field(0, ge=0)
    ambulance: int = Field(0, ge=0)
    fire_truck: int = Field(0, ge=0)


class Lane(BaseModel):
    model_config = ConfigDict(extra="ignore")
    lane_id: str
    approach: str | None = None
    queue_vehicles: int = Field(ge=0)
    queue_length_m: float = Field(ge=0)
    stopped_vehicles: int | None = Field(None, ge=0)
    occupancy: float | None = Field(None, ge=0, le=1)
    counts: LaneCounts = LaneCounts()


class QueueTelemetry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    schema_version: Literal["0.1.0"]
    message_id: str
    timestamp: datetime
    intersection_id: IntersectionId
    source_id: str = Field(min_length=1)
    inference_latency_ms: float | None = Field(None, ge=0)
    emergency_vehicle_detected: bool = False
    lanes: list[Lane] = Field(min_length=1)


# ---- contract: emergency_request -------------------------------------------------------
class EmergencyAuth(BaseModel):
    model_config = ConfigDict(extra="ignore")
    verified: bool


class EmergencyPosition(BaseModel):
    model_config = ConfigDict(extra="ignore")
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class EmergencyRoute(BaseModel):
    model_config = ConfigDict(extra="ignore")
    intersection_ids: list[IntersectionId] = []


class EmergencyRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    schema_version: Literal["0.1.0"]
    request_id: str
    timestamp: datetime
    vehicle_id: str = Field(min_length=1)
    vehicle_type: Literal["ambulance", "fire_truck"]
    request_type: Literal["request", "update", "cancel"]
    priority: int = Field(1, ge=1, le=3)
    source: str
    position: EmergencyPosition | None = None
    speed_mps: float | None = Field(None, ge=0)
    approaching_intersection_id: IntersectionId | None = None
    route: EmergencyRoute | None = None
    auth: EmergencyAuth


# ---- backend view served to the dashboard ---------------------------------------------------
class Reading(BaseModel):
    """One approach of one intersection (lanes of the same approach are aggregated)."""

    ts: datetime
    intersection_id: str
    approach: str
    queue_length_m: float = Field(ge=0)
    occupancy_pct: float = Field(ge=0, le=100)
    vehicle_counts: dict[str, int] = {}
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
