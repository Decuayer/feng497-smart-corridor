from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ManualStatus(str, Enum):
    """Nihat's manual check. A hint, not the truth: the probe measures the real state."""

    OPENED = "opened"
    FROZEN = "frozen"
    NOT_OPENED = "not_opened"
    NOT_ON_MAP = "not_on_map"
    UNCHECKED = "unchecked"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NearbyIntersection(Strict):
    id: str
    distance_m: int


class IntersectionLink(Strict):
    """A proposal from coordinates only: nobody knows yet where the camera looks."""

    id: str
    relation: Literal["own", "proxy"]
    distance_m: int
    name_match: bool
    needs_manual_verification: bool = True
    # Set from configs/camera_review.yaml: somebody looked at the picture and agrees.
    view_verified: bool = False
    approach: str | None = None  # which approach and lanes it shows; None = not known yet
    also_near: list[NearbyIntersection] = Field(default_factory=list)


class Camera(Strict):
    """One committed registry entry. Stream URLs live in cameras.local.yaml (gitignored)."""

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)
    name: str
    lat: float | None = Field(ge=-90, le=90)
    lon: float | None = Field(ge=-180, le=180)
    has_stream: bool
    shares_stream_with: list[str] = Field(default_factory=list)
    manual_status: ManualStatus
    manual_note: str | None
    checked_at: date | None
    tags: list[str]
    intersection: IntersectionLink | None
    enabled: bool
    review_note: str | None = None


class Registry(Strict):
    version: Literal[1] = 1
    cameras: list[Camera]

    def by_id(self) -> dict[str, Camera]:
        return {c.id: c for c in self.cameras}


class StreamRef(Strict):
    stream_url: str = Field(pattern=r"^https?://")
    stream_uuid: str | None


class LocalStreams(Strict):
    version: Literal[1] = 1
    streams: dict[str, StreamRef]
