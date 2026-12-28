"""The backend's own models: the per-approach view that the dashboard consumes over REST and
WebSocket, and the routing API. MQTT messages use the generated models in ``contracts/``.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .contracts.models import (
    CameraClassCounts,
    CameraDetection,
    CameraFlow,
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

    source: Literal["live_izum", "recorded_izum", "synthetic"]
    synthetic: bool
    label: Literal["LIVE · IZUM camera", "RECORDED · IZUM camera", "SYNTHETIC"]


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
    # null = could not be estimated (e.g. one picture of a snapshot visit), never 0.
    stopped: int | None = Field(ge=0)
    queue_m: float | None = Field(ge=0)
    queue_method: Literal["homography", "count_x_spacing"]  # count_x_spacing: an estimate
    by_class: dict[str, int] = {}


class CameraObservationView(BaseModel):
    """The latest analysed picture, as numbers only."""

    ts: datetime = Field(description="envelope timestamp of the observation")
    frame_captured_at: datetime
    recorded_at: datetime | None = Field(None, description="only for a replayed recording")
    frame_age_ms: int
    counts_by_class: CameraClassCounts  # null = the model cannot detect the class, never 0
    stopped: int | None = Field(None, description="whole picture; null = not estimable")
    lanes: list[CameraLaneReading]
    model: CameraModel
    timing: CameraTiming


CameraStateView = Literal["STARTING", "ONLINE", "DEGRADED", "FROZEN", "OFFLINE", "BACKOFF", "STALE"]


class CameraSamplingView(BaseModel):
    """How the edge samples the camera (message `sampling`, else the registry)."""

    mode: Literal["stream", "snapshot"]
    expected_interval_s: float = Field(gt=0)


class CameraReview(BaseModel):
    """Result of looking at the camera's picture (registry)."""

    verdict: Literal["counted", "usable", "unsuitable", "offline_at_source"]
    checked_at: str = Field(description="date of the check")
    note: str


class CameraFlowLatest(BaseModel):
    """The latest completed count bins (vehicles that passed each lane's count line).
    Observability only (ADR 0006); recorded flows may calibrate only the twin's demand
    (ADR 0008)."""

    last_1min: CameraFlow | None
    last_5min: CameraFlow | None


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
    has_roi: bool = Field(description="lanes are drawn; without, whole-picture counts only")
    sampling: CameraSamplingView | None = Field(description="None = a stream at about 2 Hz")
    priority_tier: Literal[1, 2, 3] | None = Field(description="fleet priority, registry")
    review: CameraReview | None = Field(None, description="registry; None = never reviewed")
    stale_after_s: float = Field(description="no observation for this long -> STALE")
    provenance: CameraProvenance | None = Field(description="None until the first message")
    state: CameraStateView | None = Field(description="STALE when observations stopped")
    reported_state: CameraStateView | None = Field(description="last state the edge reported")
    fps: float | None
    availability: float | None
    stale: bool
    last_seen: datetime | None = Field(description="arrival of the last observation")
    age_s: float | None
    observation: CameraObservationView | None
    flow: CameraFlowLatest | None = Field(
        default=None, description="latest count bins; None for cameras without tracking"
    )


class CameraDetail(CameraSummary):
    """GET /cameras/{camera_id}: also the boxes of the latest picture (no history of boxes)."""

    detections: list[CameraDetection]


class CameraHistoryPoint(BaseModel):
    ts: datetime
    count: int
    stopped: int | None  # null = not estimable, never 0
    queue_m: float | None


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


class CameraBatch(BaseModel):
    """The `camera_batch` WebSocket event: what the once-per-second housekeeping tick has for
    several cameras at once, in one event (a fleet of 60+ cameras must not flood clients). Each
    camera still appears at most once per tick and CAMERA_WS_MAX_HZ."""

    cameras: list[CameraSummary]
    health: list[CameraHealthEvent]
