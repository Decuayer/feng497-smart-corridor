"""Fleet ingestion, inference and telemetry: what `corridor_edge fleet` runs.

One detector for the whole fleet, in one thread, batched across cameras. Stream pictures come
from the latest-frame slots (as `run`); snapshot bursts wait in a small bounded queue (the
oldest is dropped, counted, when it is full) and are dropped when older than
fleet.max_burst_age_s. Every message carries `sampling`, so the backend can judge freshness per
camera. Observability only: nothing here is an input to signal control.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from corridor_edge.cameras.models import Registry
from corridor_edge.cameras.state import CameraStates
from corridor_edge.detect.classes import ClassMap
from corridor_edge.detect.detector import Detection, Detector
from corridor_edge.health.machine import Change
from corridor_edge.ingest.config import LiveSettings, Source
from corridor_edge.ingest.slots import Frame
from corridor_edge.ingest.supervisor import BurstFrame
from corridor_edge.pipeline import Samples, annotate
from corridor_edge.roi.models import Roi
from corridor_edge.roi.queue import LaneEstimator, stopped_total
from corridor_edge.telemetry.messages import Messages, validate
from corridor_edge.telemetry.sinks import Sinks
from corridor_edge.timing import cancel_and_wait

from .killswitch import KillSwitch
from .models import FleetPlan
from .runner import FleetSupervisor

log = logging.getLogger("corridor_edge.fleet")

POLL_S = 0.05


@dataclass
class Burst:
    source: Source
    frames: list[BurstFrame]


@dataclass
class Latest:
    frame: Frame
    detections: list[Detection]
    lanes: list[dict] | None
    stopped: int | None
    burst_frames: int | None


class FleetPipeline:
    def __init__(
        self,
        sources: list[Source],
        settings: LiveSettings,
        plan: FleetPlan,
        registry: Registry,
        classes: ClassMap,
        detector: Detector,
        sinks: Sinks,
        states: CameraStates | None = None,
        on_state=lambda states: None,
        drop_log: Path | None = None,
        rois: dict[str, Roi] | None = None,
        kill: KillSwitch | None = None,
        samples: Samples | None = None,
    ) -> None:
        self.settings, self.sinks, self.detector, self.samples = settings, sinks, detector, samples
        self.supervisor = FleetSupervisor(
            sources,
            settings,
            plan,
            states=states,
            on_state=on_state,
            on_health=self._health,
            on_burst=self._burst,
            drop_log=drop_log,
            kill=kill,
        )
        self.fleet = self.supervisor
        self.health = {c.source.id: c.health for c in self.supervisor.cameras}
        self.messages = Messages(
            registry.by_id(),
            {s.id: s.camera_ids for s in sources},
            classes,
            detector,
            settings.model,
            synthetic=settings.synthetic or settings.model.kind == "stub",
        )
        self.lanes = {
            cid: LaneEstimator(roi, settings.queue)
            for cid, roi in (rois or {}).items()
            if cid in self.health
        }
        self.names = {c.id: c.name for c in registry.cameras}
        self.stream_ids = [s.id for s in sources if s.mode == "stream"]
        self.bursts: deque[Burst] = deque()
        self.previous: dict[str, tuple[float, list[Detection]]] = {}
        self.latest: dict[str, Latest] = {}
        self.analysed: Counter[str] = Counter()
        self.counts: Counter[str] = Counter()
        self.vehicles: dict[str, deque] = {}
        self.inference_ms: deque[float] = deque(maxlen=10_000)
        self.dropped = Counter({"queue_full": 0, "too_old": 0})
        self.invalid = 0
        self.seq = 0
        self.started_at = datetime.now(timezone.utc)
        self._wall0 = time.monotonic()
        self._turn = 0

    # ---- inputs ---------------------------------------------------------------------------
    def _burst(self, source: Source, frames: list[BurstFrame]) -> None:
        if len(self.bursts) >= self.settings.fleet.inference_queue:
            self.bursts.popleft()
            self.dropped["queue_full"] += 1
        self.bursts.append(Burst(source, frames))

    def _health(self, change: Change) -> None:
        sampling = self.supervisor.sampling(change.camera_id)
        self._send(self.messages.health(change, self.health[change.camera_id], sampling))

    def _send(self, message: dict) -> None:
        if self.settings.sinks.validate_messages:
            try:
                validate(message)
            except ValueError as exc:
                self.invalid += 1
                log.error("invalid %s, not sent: %s", message["type"], exc)
                return
        self.sinks.send(message)

    # ---- inference ------------------------------------------------------------------------
    def _due(self) -> tuple[list[Frame], list[Burst]]:
        now = time.monotonic()
        frames = []
        n = len(self.stream_ids)
        for k in range(n):
            cid = self.stream_ids[(self._turn + k) % n]
            frame = self.supervisor.frames.take(cid)
            if frame is None:
                continue
            if now - frame.received > self.settings.model.max_frame_age_s:
                self.dropped["too_old"] += 1
                continue
            frames.append(frame)
        self._turn = (self._turn + 1) % max(n, 1)
        bursts = []
        while self.bursts:
            burst = self.bursts.popleft()
            if now - burst.frames[-1].received > self.settings.fleet.max_burst_age_s:
                self.dropped["too_old"] += 1
                continue
            bursts.append(burst)
        return frames, bursts

    async def _infer(self) -> None:
        loop = asyncio.get_running_loop()
        size = self.settings.model.batch_size
        with ThreadPoolExecutor(1, thread_name_prefix="inference") as pool:
            while True:
                frames, bursts = self._due()
                images = [f.image for f in frames] + [b.image for x in bursts for b in x.frames]
                if not images:
                    await asyncio.sleep(POLL_S)
                    continue
                results: list[list[Detection]] = []
                began = time.perf_counter()
                for start in range(0, len(images), size):
                    batch = images[start : start + size]
                    results += await loop.run_in_executor(pool, self.detector.predict, batch)
                per_picture = (time.perf_counter() - began) * 1000 / len(images)
                self.inference_ms.extend([per_picture] * len(images))
                k = 0
                for frame in frames:
                    self._safe(self._stream_result, frame, results[k], per_picture)
                    k += 1
                for burst in bursts:
                    n = len(burst.frames)
                    self._safe(self._burst_result, burst, results[k : k + n], per_picture)
                    k += n

    def _safe(self, handler, *args) -> None:
        try:
            handler(*args)
        except Exception:  # a sink or lane problem must not stop the analysis
            log.exception("result handling failed")

    def _stream_result(self, frame: Frame, detections: list[Detection], ms: float) -> None:
        cid = frame.camera_id
        earlier = self.previous.get(cid)
        stopped = stopped_total(
            detections,
            earlier[1] if earlier else None,
            frame.received - earlier[0] if earlier else None,
            self.settings.queue,
        )
        self.previous[cid] = (frame.received, detections)
        lanes = self._lanes(cid, frame, detections)
        self._publish(frame, detections, ms, lanes, stopped, None)

    def _burst_result(self, burst: Burst, results: list[list[Detection]], ms: float) -> None:
        cid = burst.source.id
        lanes, stopped = None, None
        frames = burst.frames
        for i, (bf, detections) in enumerate(zip(frames, results, strict=True)):
            frame = self._frame(cid, bf)
            lanes = self._lanes(cid, frame, detections)
            if i:
                stopped = stopped_total(
                    detections, results[i - 1], bf.received - frames[i - 1].received,
                    self.settings.queue,
                )  # fmt: skip
        self._publish(frame, results[-1], ms, lanes, stopped, len(frames))

    def _frame(self, camera_id: str, bf: BurstFrame) -> Frame:
        self.seq += 1
        return Frame(camera_id, bf.captured_at, bf.received, self.seq, bf.image)

    def _lanes(self, cid: str, frame: Frame, detections: list[Detection]) -> list[dict] | None:
        estimator = self.lanes.get(cid)
        if not estimator:
            return None
        height, width = frame.image.shape[:2]
        return estimator.estimate(detections, width, height, frame.received)

    def _publish(
        self,
        frame: Frame,
        detections: list[Detection],
        ms: float,
        lanes: list[dict] | None,
        stopped: int | None,
        burst_frames: int | None,
    ) -> None:
        cid = frame.camera_id
        self.analysed[cid] += 1
        self.counts.update(d.cls for d in detections)
        self.vehicles.setdefault(cid, deque(maxlen=200)).append(len(detections))
        sampling = self.supervisor.sampling(cid, burst_frames)
        self._send(
            self.messages.observation(
                frame, detections, ms, self.health[cid], lanes, stopped, sampling
            )
        )
        self.latest[cid] = Latest(frame, detections, lanes, stopped, burst_frames)
        if self.samples:
            self.samples.offer(frame, detections, self.lanes.get(cid), lanes)

    async def run(self, stop: asyncio.Event) -> None:
        worker = asyncio.create_task(self._infer(), name="inference")
        try:
            await self.supervisor.run(stop)
        finally:
            await cancel_and_wait([worker])
            self.sinks.close()

    # ---- preview and reports --------------------------------------------------------------
    def annotated(self, camera_id: str, width: int | None = None) -> np.ndarray | None:
        """The newest analysed picture of one camera with boxes and lanes, in memory only."""
        latest = self.latest.get(camera_id)
        if latest is None:
            return None
        estimator = self.lanes.get(camera_id)
        age = (datetime.now(timezone.utc) - latest.frame.captured_at).total_seconds()
        title = f"{camera_id} {self.health[camera_id].state.value} {age:.0f}s ago"
        image = annotate(
            latest.frame.image,
            latest.detections,
            title,
            estimator.polygons if estimator else None,
            latest.lanes,
        )
        if width and image.shape[1] > width:
            height = round(image.shape[0] * width / image.shape[1])
            image = cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
        return image

    def annotated_latest(self) -> list[np.ndarray]:
        return [img for cid in sorted(self.latest) if (img := self.annotated(cid)) is not None]

    def inference_stats(self) -> dict:
        ms = np.array(self.inference_ms) if self.inference_ms else None
        return {
            "analysed": sum(self.analysed.values()),
            "inference_ms_p50": round(float(np.percentile(ms, 50)), 1) if ms is not None else None,
            "inference_ms_p95": round(float(np.percentile(ms, 95)), 1) if ms is not None else None,
            "bursts_waiting": len(self.bursts),
            "dropped": dict(self.dropped),
        }

    def health_report(self) -> dict:
        fleet = self.supervisor.fleet_report()
        now = datetime.now(timezone.utc)
        cameras = []
        for cid, health in self.health.items():
            latest = self.latest.get(cid)
            plan = fleet["cameras"][cid]
            refresh_age = (now - latest.frame.captured_at).total_seconds() if latest else None
            cameras.append(
                {
                    "camera_id": cid,
                    "name": self.names.get(cid, cid),
                    "state": health.state.value,
                    "reason": health.reason,
                    "mode": plan["mode"],
                    "probation": plan["probation"],
                    "expected_interval_s": plan["expected_interval_s"],
                    "achieved_interval_s": plan["achieved_interval_s"],
                    "next_visit_in_s": plan["next_visit_in_s"],
                    "refresh_age_s": None if refresh_age is None else round(refresh_age, 1),
                    "vehicles": len(latest.detections) if latest else None,
                    "stopped": latest.stopped if latest else None,
                    "has_roi": cid in self.lanes,
                    "lanes": latest.lanes if latest else None,
                    "availability": round(health.availability, 3),
                    "analysed": self.analysed[cid],
                }
            )
        stats = self.inference_stats()
        return {
            "cameras": cameras,
            "fleet": {k: v for k, v in fleet.items() if k != "cameras"},
            **stats,
            "stopped_by_guard": self.supervisor.gate.trip_reason,
            "connections": self.supervisor.gate.open_now,
        }

    def summary(self) -> dict:
        stats = self.inference_stats()
        report = self.health_report()
        elapsed = max(time.monotonic() - self._wall0, 1e-9)
        online = [c for c in report["cameras"] if c["analysed"]]
        means = {
            cid: round(sum(v) / len(v), 2) for cid, v in self.vehicles.items() if v
        }  # mean vehicles per analysed picture
        return {
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "minutes": round((datetime.now(timezone.utc) - self.started_at).seconds / 60, 1),
            **stats,
            "pictures_per_minute": round(stats["analysed"] * 60 / elapsed, 1),
            "cameras_total": len(report["cameras"]),
            "cameras_with_data": len(online),
            "detections_by_class": dict(self.counts),
            "mean_vehicles_per_picture": means,
            "achieved_interval_s": {
                c["camera_id"]: c["achieved_interval_s"]
                for c in report["cameras"]
                if c["achieved_interval_s"]
            },
            "fleet": report["fleet"],
            "model": self.messages.model,
            "invalid_messages": self.invalid,
            "sink_failures": self.sinks.failures,
            "stopped_by_guard": self.supervisor.gate.trip_reason,
            "load_avg_1m": round(os.getloadavg()[0], 2),
            **{f"ingest_{k}": v for k, v in self.supervisor.stats().items()},
        }
