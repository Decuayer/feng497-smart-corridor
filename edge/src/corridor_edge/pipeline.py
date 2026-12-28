"""Ingestion, inference and telemetry together: what `corridor_edge run` runs."""

import asyncio
import logging
import os
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from corridor_edge.cameras.models import Registry
from corridor_edge.cameras.state import CameraStates
from corridor_edge.detect.classes import ClassMap
from corridor_edge.detect.detector import Detection, Detector
from corridor_edge.detect.loop import InferenceLoop
from corridor_edge.flow.engine import FlowEngine
from corridor_edge.health.machine import Change
from corridor_edge.ingest.config import LiveSettings, Source
from corridor_edge.ingest.slots import Frame
from corridor_edge.ingest.supervisor import Supervisor
from corridor_edge.roi.models import Roi
from corridor_edge.roi.queue import LaneEstimator
from corridor_edge.telemetry.messages import Messages, validate
from corridor_edge.telemetry.sinks import Sinks
from corridor_edge.timing import cancel_and_wait

log = logging.getLogger("corridor_edge.live")

COLOURS = {"car": (0, 200, 0), "bus": (0, 140, 255), "light_commercial": (255, 120, 0)}


def queue_text(lane: dict) -> str:
    """'12.5m', or '?' while the queue cannot be estimated (null in the message)."""
    return "?" if lane.get("queue_m") is None else f"{lane['queue_m']:g}m"


def annotate(
    image: np.ndarray,
    detections: list[Detection],
    title: str,
    lanes: dict[str, np.ndarray] | None = None,
    counts: list[dict] | None = None,
) -> np.ndarray:
    out = image.copy()
    text = {
        lane["id"]: f"{lane['id']} n={lane['count']} q={queue_text(lane)}" for lane in counts or []
    }
    for lane_id, polygon in (lanes or {}).items():
        pts = polygon.astype(np.int32)
        cv2.polylines(out, [pts], True, (0, 220, 255), 1)
        cv2.putText(out, text.get(lane_id, lane_id), tuple(pts[0]), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (0, 220, 255), 1, cv2.LINE_AA)  # fmt: skip
    for d in detections:
        x1, y1, x2, y2 = map(int, d.xyxy)
        colour = COLOURS.get(d.cls, (0, 0, 255))
        cv2.rectangle(out, (x1, y1), (x2, y2), colour, 2)
        cv2.putText(out, f"{d.cls} {d.conf:.2f}", (x1, max(12, y1 - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, colour, 1, cv2.LINE_AA)  # fmt: skip
    cv2.putText(
        out, title, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2, cv2.LINE_AA
    )
    return out


class Samples:
    """Annotated pictures every `every_s` seconds per camera, for checking by eye. Local only:
    they show people and number plates."""

    def __init__(self, directory: Path, every_s: float) -> None:
        self.directory, self.every_s = directory, every_s
        self._last: dict[str, float] = {}
        self.saved: list[Path] = []

    def offer(
        self,
        frame: Frame,
        detections: list[Detection],
        lanes: LaneEstimator | None = None,
        counts: list[dict] | None = None,
    ) -> None:
        now = time.monotonic()
        if now - self._last.get(frame.camera_id, -1e9) < self.every_s:
            return
        self._last[frame.camera_id] = now
        stamp = frame.captured_at.strftime("%Y%m%dT%H%M%SZ")
        path = self.directory / f"{frame.camera_id}_{stamp}_{frame.seq:06d}.jpg"
        path.parent.mkdir(parents=True, exist_ok=True)
        polygons = lanes.polygons if lanes else None
        title = f"{frame.camera_id} {stamp}"
        cv2.imwrite(str(path), annotate(frame.image, detections, title, polygons, counts))
        self.saved.append(path)


class Pipeline:
    def __init__(
        self,
        sources: list[Source],
        settings: LiveSettings,
        registry: Registry,
        classes: ClassMap,
        detector: Detector,
        sinks: Sinks,
        states: CameraStates | None = None,
        on_state=lambda states: None,
        samples: Samples | None = None,
        drop_log: Path | None = None,
        rois: dict[str, Roi] | None = None,
    ) -> None:
        self.settings, self.sinks, self.samples = settings, sinks, samples
        self.supervisor = Supervisor(
            sources,
            settings,
            states=states,
            on_state=on_state,
            on_health=self._health,
            drop_log=drop_log,
        )
        self.health = {c.source.id: c.health for c in self.supervisor.cameras}
        self.messages = Messages(
            registry.by_id(),
            {s.id: s.camera_ids for s in sources},
            classes,
            detector,
            settings.model,
            synthetic=settings.synthetic or settings.model.kind == "stub",
        )
        self.inference = InferenceLoop(
            self.supervisor.frames, [s.id for s in sources], detector, settings.model, self._result
        )
        self.lanes = {
            camera_id: LaneEstimator(roi, settings.queue)
            for camera_id, roi in (rois or {}).items()
            if camera_id in self.health
        }
        # Flow counting needs tracking, so a persistent stream (not snapshots) and count lines.
        self.flows = {
            camera_id: FlowEngine(roi)
            for camera_id, roi in (rois or {}).items()
            if settings.flow_counting
            and roi.count_lines
            and camera_id in self.health
            and camera_id in settings.stream_ids
        }
        self.pending_flow: dict[str, list[dict]] = {}
        self.latest: dict[str, tuple[Frame, list[Detection], list[dict] | None]] = {}
        self.counts: Counter[str] = Counter()
        self.invalid = 0
        self.started_at = datetime.now(timezone.utc)

    def _send(self, message: dict) -> None:
        if self.settings.sinks.validate_messages:
            try:
                validate(message)
            except ValueError as exc:
                self.invalid += 1
                log.error("invalid %s, not sent: %s", message["type"], exc)
                return
        self.sinks.send(message)

    def _health(self, change: Change) -> None:
        self._send(self.messages.health(change, self.health[change.camera_id]))

    def _result(self, frame: Frame, detections: list[Detection], inference_ms: float) -> None:
        self.counts.update(d.cls for d in detections)
        health = self.health[frame.camera_id]
        estimator = self.lanes.get(frame.camera_id)
        lanes = None
        if estimator:
            height, width = frame.image.shape[:2]
            lanes = estimator.estimate(detections, width, height, frame.received)
        flow = self._flow(frame, detections)
        self._send(
            self.messages.observation(frame, detections, inference_ms, health, lanes, flow=flow)
        )
        self.latest[frame.camera_id] = (frame, detections, lanes)
        if self.samples:
            self.samples.offer(frame, detections, estimator, lanes)

    def _flow(self, frame: Frame, detections: list[Detection]) -> dict | None:
        """Track and count; returns at most one completed bin per observation."""
        engine = self.flows.get(frame.camera_id)
        if engine is None:
            return None
        height, width = frame.image.shape[:2]
        t = frame.captured_at.timestamp()
        engine.process(detections, t, width, height)
        pending = self.pending_flow.setdefault(frame.camera_id, [])
        pending += engine.completed(t)
        return pending.pop(0) if pending else None

    async def run(self, stop: asyncio.Event) -> None:
        worker = asyncio.create_task(self.inference.run(), name="inference")
        try:
            await self.supervisor.run(stop)
        finally:
            await cancel_and_wait([worker])
            self.sinks.close()

    def annotated_latest(self) -> list[np.ndarray]:
        """Newest analysed picture per camera, with boxes and lanes (for the preview)."""
        tiles = []
        for camera_id, (frame, detections, lanes) in sorted(self.latest.items()):
            estimator = self.lanes.get(camera_id)
            age = (datetime.now(timezone.utc) - frame.captured_at).total_seconds()
            title = f"{camera_id} {self.health[camera_id].state.value} {age:.0f}s ago"
            polygons = estimator.polygons if estimator else None
            tiles.append(annotate(frame.image, detections, title, polygons, lanes))
        return tiles

    def health_report(self) -> dict:
        analysed = self.inference.stats()
        cameras = []
        for camera_id, health in self.health.items():
            age = health.frame_age_s
            latest = self.latest.get(camera_id)
            lanes = latest[2] if latest else None
            cameras.append(
                {
                    "camera_id": camera_id,
                    "state": health.state.value,
                    "reason": health.reason,
                    "fps": round(health.fps, 2),
                    "frame_age_s": None if age is None else round(age, 1),
                    "availability": round(health.availability, 3),
                    "analysed": self.inference.done[camera_id],
                    "lanes": (
                        " ".join(f"{x['id']}:{x['count']}/{queue_text(x)}" for x in lanes)
                        if lanes
                        else ""
                    ),
                }
            )
        return {
            "cameras": cameras,
            "analysed": analysed["analysed"],
            "inference_ms_p50": analysed["inference_ms_p50"],
            "inference_ms_p95": analysed["inference_ms_p95"],
            "stopped_by_guard": self.supervisor.gate.trip_reason,
            "connections": self.supervisor.gate.open_now,
        }

    def summary(self) -> dict:
        analysed = self.inference.stats()
        frames = analysed["analysed"] or 1
        return {
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "minutes": round((datetime.now(timezone.utc) - self.started_at).seconds / 60, 1),
            **analysed,
            "detections_by_class": dict(self.counts),
            "per_picture_mean": {c: round(n / frames, 2) for c, n in self.counts.items()},
            "model": self.messages.model,
            "invalid_messages": self.invalid,
            "sink_failures": self.sinks.failures,
            "stopped_by_guard": self.supervisor.gate.trip_reason,
            "load_avg_1m": round(os.getloadavg()[0], 2),
            **{f"ingest_{k}": v for k, v in self.supervisor.stats().items()},
        }
