"""The backend's own models: the per-approach view that the dashboard consumes over REST and
WebSocket, and the routing API. MQTT messages use the generated models in ``contracts/``.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .contracts.models import (
    CameraClassCounts,
    CameraDetection,
    CameraIntersectionLink,
    CameraModel,
    CameraTiming,
    Position,
)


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


# ---- live IZUM cameras: observability only (app/cameras.py) -------------------------------------
class CameraProvenance(BaseModel):
    """Where the numbers come from. The dashboard always shows `label`."""

    source: Literal["live_izum", "synthetic"]
    synthetic: bool
    label: Literal["LIVE · IZUM camera", "SYNTHETIC"]


class CameraLaneInfo(BaseModel):
    """A lane of the camera's ROI (registry/cameras.json)."""

    index: int = Field(ge=1, description="1-based order of the lane in the ROI file")
    lane_id: str
    lane_map_id: str | None = Field(description="id in registry/lane_map.json, if the light has it")
    approach: str
    direction: str
    description: str = ""


class CameraLaneReading(CameraLaneInfo):
    count: int = Field(ge=0)
    stopped: int = Field(ge=0)
    queue_m: float = Field(ge=0)
    queue_method: Literal["homography", "count_x_spacing"]  # count_x_spacing: an estimate
    by_class: dict[str, int] = {}


class CameraObservationView(BaseModel):
    """The latest analysed picture, as numbers only."""

    ts: datetime = Field(description="envelope timestamp of the observation")
    frame_captured_at: datetime
    frame_age_ms: int
    counts_by_class: CameraClassCounts  # null = the model cannot detect the class, never 0
    lanes: list[CameraLaneReading]
    model: CameraModel
    timing: CameraTiming


CameraStateView = Literal["STARTING", "ONLINE", "DEGRADED", "FROZEN", "OFFLINE", "BACKOFF", "STALE"]


class CameraSummary(BaseModel):
    """GET /cameras and the `camera` WebSocket event (no detections)."""

    camera_id: str
    display_name: str
    registered: bool = Field(description="listed in registry/cameras.json")
    location: Position | None
    intersection: CameraIntersectionLink | None = Field(
        description="mapping from the registry; only for unregistered cameras from the message"
    )
    view_verified: bool
    queue_is_estimate: bool = Field(description="no homography: queue = stopped x 7.5 m")
    lanes: list[CameraLaneInfo]
    provenance: CameraProvenance | None = Field(description="None until the first message")
    state: CameraStateView | None = Field(description="STALE when observations stopped")
    reported_state: CameraStateView | None = Field(description="last state the edge reported")
    fps: float | None
    availability: float | None
    stale: bool
    last_seen: datetime | None = Field(description="arrival of the last observation")
    age_s: float | None
    observation: CameraObservationView | None


class CameraDetail(CameraSummary):
    """GET /cameras/{camera_id}: also the boxes of the latest picture (no history of boxes)."""

    detections: list[CameraDetection]


class CameraHistoryPoint(BaseModel):
    ts: datetime
    count: int
    stopped: int
    queue_m: float


class CameraHealthEvent(BaseModel):
    """The `camera_health` WebSocket event: sent when the state or the stale flag changes."""

    camera_id: str
    state: CameraStateView | None
    previous: CameraStateView | None
    reason: str | None
    stale: bool
    availability: float | None
    last_seen: datetime | None
    provenance: CameraProvenance | None
