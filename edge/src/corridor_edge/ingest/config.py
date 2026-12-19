"""configs/live.yaml, with overrides from the environment.

EDGE_LIVE__<SECTION>__<KEY>=<YAML value> overrides one key, e.g.
EDGE_LIVE__GATE__STOP_WINDOW_S=600 or EDGE_LIVE__SELECTION__IDS='["tekel-meydani"]'.
"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from corridor_edge.cameras.models import Camera, LocalStreams, Registry
from corridor_edge.cameras.registry import unique_streams
from corridor_edge.detect.detector import ModelSettings
from corridor_edge.fleet.models import FleetSettings
from corridor_edge.health.machine import HealthSettings
from corridor_edge.preview.server import PreviewSettings
from corridor_edge.roi.queue import QueueSettings
from corridor_edge.stream.reader import StreamSettings

from .gate import GateSettings


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Selection(Section):
    """A camera is selected by tag or by id, unless it is excluded."""

    tags: list[str] = Field(default_factory=list)
    ids: list[str] = Field(default_factory=lambda: ["tekel-meydani"])
    exclude: list[str] = Field(default_factory=list)


class Rates(Section):
    """ASSUMPTION: no camera needs more than 5 pictures per second."""

    stream_hz: float = Field(2.0, gt=0, le=5, description="pictures analysed per second")
    # Decided by Demir on 2026-12-11, to spare the municipal server: never more often.
    snapshot_every_s: float = Field(900.0, ge=900)


class Freeze(Section):
    window_s: float = Field(15.0, gt=0)
    eps: float = Field(0.5, ge=0)


class Reconnect(Section):
    """After a server-side drop (stream cut, empty reply, no answer, 5xx)."""

    after_drop_s: float = Field(60.0, ge=0, description="never reconnect sooner")
    after_drop_jitter_s: float = Field(30.0, ge=0, description="plus up to this much")
    # The server closes healthy streams after 2-3 min (seen 2026-12-11 and 2026-12-12): a
    # session limit, not trouble. A close after at least this long, of a stream that delivered
    # pictures, is a "session rotation": logged, followed by a short wait (decided by Demir,
    # 2026-12-12), and counted towards the stop rule only if the next connection fails.
    # ASSUMPTION: closes between 30 s and this age still count, to stay on the safe side.
    rotation_min_age_s: float = Field(60.0, gt=0)
    after_rotation_s: float = Field(10.0, ge=0, description="wait after a session rotation")
    after_rotation_jitter_s: float = Field(5.0, ge=0, description="plus up to this much")


class SinkSettings(Section):
    jsonl: bool = True  # data/raw/edge_telemetry/<date>.jsonl (gitignored)
    stdout: bool = False
    # Broker from EDGE_MQTT_*. Without a broker the run goes on and JSONL keeps everything.
    mqtt: bool = True
    validate_messages: bool = True


ENV_PREFIX = "EDGE_LIVE__"


def env_overrides(data: dict, environ: Mapping[str, str]) -> dict:
    for key in sorted(k for k in environ if k.startswith(ENV_PREFIX)):
        *parents, leaf = key[len(ENV_PREFIX) :].lower().split("__")
        node = data
        for name in parents:
            node = node.setdefault(name, {})
            if not isinstance(node, dict):
                raise ValueError(f"{key}: {name} is not a section")
        try:
            node[leaf] = yaml.safe_load(environ[key])
        except yaml.YAMLError as exc:
            raise ValueError(f"{key}: {exc}") from exc
    return data


class LiveSettings(Section):
    selection: Selection = Field(default_factory=Selection)
    stream_ids: list[str] = Field(
        default_factory=lambda: ["tekel-meydani"],
        description="keep these connected; every other selected camera takes snapshots",
    )
    min_height: int = Field(200, ge=0, description="smaller first pictures are previews")
    min_fps: float = Field(2.0, ge=0, description="slower streams are DEGRADED")
    stats_every_s: float = Field(30.0, gt=0)
    rates: Rates = Field(default_factory=Rates)
    gate: GateSettings = Field(default_factory=GateSettings)
    stream: StreamSettings = Field(default_factory=StreamSettings)
    freeze: Freeze = Field(default_factory=Freeze)
    health: HealthSettings = Field(default_factory=HealthSettings)
    model: ModelSettings = Field(default_factory=ModelSettings)
    offline_model: ModelSettings | None = Field(
        None, description="model of the offline count (`flows`); None = the live model"
    )
    sinks: SinkSettings = Field(default_factory=SinkSettings)
    reconnect: Reconnect = Field(default_factory=Reconnect)
    queue: QueueSettings = Field(default_factory=QueueSettings)
    preview: PreviewSettings = Field(default_factory=PreviewSettings)
    fleet: FleetSettings = Field(default_factory=FleetSettings)
    flow_counting: bool = Field(
        True,
        description="count vehicles that pass the ROI count lines on persistent-stream cameras "
        "(stream_ids) and send each completed 1-/5-minute bin as `flow` (observability only)",
    )
    synthetic: bool = Field(
        False,
        description="the pictures are not from IZUM (fake server, tests): messages say "
        "synthetic. The stub detector always counts as synthetic.",
    )

    @classmethod
    def load(cls, path: Path, environ: Mapping[str, str] = os.environ) -> "LiveSettings":
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            return cls.model_validate(env_overrides(data, environ))
        except (OSError, yaml.YAMLError, ValidationError) as exc:
            raise ValueError(f"{path}: {exc}") from exc


class Source(Section):
    """One unique stream and the cameras it stands for."""

    url: str = Field(repr=False)  # never in logs
    camera_ids: list[str]
    mode: Literal["stream", "snapshot"]
    hz: float

    @property
    def id(self) -> str:
        return self.camera_ids[0]


def select_sources(
    registry: Registry, streams: LocalStreams, settings: LiveSettings
) -> list[Source]:
    """Raises ValueError when the selection cannot work with the allowed connections."""
    chosen = settings.selection
    if unknown := {*chosen.ids, *chosen.exclude, *settings.stream_ids} - set(registry.by_id()):
        raise ValueError(f"unknown camera ids in the live config: {sorted(unknown)}")

    def wanted(c: Camera) -> bool:
        hit = c.id in chosen.ids or bool(set(chosen.tags) & set(c.tags))
        return hit and c.enabled and c.id not in chosen.exclude

    sources = []
    for url, ids in unique_streams([c for c in registry.cameras if wanted(c)], streams):
        stream = bool(set(ids) & set(settings.stream_ids))
        sources.append(
            Source(
                url=url,
                camera_ids=ids,
                mode="stream" if stream else "snapshot",
                hz=settings.rates.stream_hz if stream else 1 / settings.rates.snapshot_every_s,
            )
        )
    if not sources:
        raise ValueError("the live config selects no camera that has a stream URL")
    if missing := set(settings.stream_ids) - {i for s in sources for i in s.camera_ids}:
        raise ValueError(f"stream_ids are not selected or have no URL: {sorted(missing)}")
    kept = sum(s.mode == "stream" for s in sources)
    limit = settings.gate.max_connections
    if kept > limit or (kept == limit and len(sources) > kept):
        raise ValueError(
            f"{kept} permanent stream(s) and {len(sources) - kept} snapshot camera(s) cannot "
            f"share {limit} connection(s): permanent streams would block the others"
        )
    return sources
