from datetime import datetime
from enum import Enum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from corridor_edge.stream.reader import StreamSettings


class Result(str, Enum):
    ONLINE = "ONLINE"
    DEGRADED = "DEGRADED"
    FROZEN = "FROZEN"
    NO_FRAMES = "NO_FRAMES"
    HTTP_ERROR = "HTTP_ERROR"
    TIMEOUT = "TIMEOUT"
    DECODE_ERROR = "DECODE_ERROR"


class ProbeSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempts: int = Field(3, ge=1, le=5, description="per round, while the server is down")
    outage_margin_s: float = Field(1.0, ge=0, description="added around a failed attempt")
    retry_pause_s: float = Field(30.0, ge=0)
    concurrency: int = Field(4, ge=1, le=6)
    budget_s: float = Field(20.0, gt=0, description="hard limit per camera")
    observe_s: float = Field(10.0, gt=0, description="watch time after the first frame")
    freeze_static_s: float = Field(8.0, gt=0, description="no change this long = suspected")
    freeze_eps: float = Field(0.5, ge=0)
    confirm_max_age_s: float = Field(3600.0, gt=0, description="older flags confirm nothing")
    min_fps: float = Field(2.0, ge=0)
    min_height: int = Field(240, ge=0)
    max_decode_error_ratio: float = Field(0.2, ge=0, le=1)
    stop_after_rate_limited: int = Field(3, ge=1, description="429s on this many cameras")
    stop_after_cut_streams: int = Field(
        2, ge=1, description="streams that the server closed in one round = it is in trouble"
    )
    stream: StreamSettings = Field(default_factory=StreamSettings)

    @classmethod
    def load(cls, path: Path) -> "ProbeSettings":
        try:
            return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
        except (OSError, yaml.YAMLError, ValidationError) as exc:
            raise ValueError(f"{path}: {exc}") from exc


class ProbeRecord(BaseModel):
    """One unique stream in one round. Never holds the stream URL."""

    round: int
    camera_ids: list[str]  # more than one when cameras share a stream
    started_at: datetime
    result: Result
    reason: str | None = None
    error_class: str | None = None
    http_status: int | None = None
    content_type: str | None = None
    first_frame_s: float | None = None
    observed_s: float | None = None
    frames: int = 0
    fps: float | None = None
    width: int | None = None
    height: int | None = None
    mean_jpeg_bytes: int | None = None
    bytes_received: int = 0
    decode_errors: int = 0
    frozen_suspected: bool = False
    static_s: float | None = None
    max_diff: float | None = None
    last_sha1: str | None = None
    source_lag_s: float | None = None  # receive time minus the server's own part timestamp
    boundary_scan: bool = False
    attempt: int = 1
    # False = no other stream was running at that moment, so the whole server may have been down.
    # Such a record says nothing about the camera and is left out of every statistic.
    conclusive: bool = True


class RoundRecord(BaseModel):
    """Written last, so a round without it was interrupted."""

    round: int
    started_at: datetime
    finished_at: datetime
    load_avg_1m: float | None
    streams: int
    inconclusive: list[str] = Field(default_factory=list)
    skipped_blocked: list[str] = Field(default_factory=list)
