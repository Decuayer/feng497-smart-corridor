"""Inference loop: takes the newest unseen picture of each camera, in batches.

Backpressure without queues: a camera's slot holds one picture, so a slow detector only means
pictures are overwritten (counted) and never that latency grows. Pictures older than
max_frame_age_s are dropped (counted). The start camera rotates, so all get their turn.
Inference runs in one dedicated thread: Torch and MPS stay on one thread, the event loop free.
"""

import asyncio
import logging
import time
from collections import Counter, deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from corridor_edge.ingest.slots import Frame, LatestFrames

from .detector import Detection, Detector, ModelSettings

log = logging.getLogger("corridor_edge.detect")

POLL_S = 0.02


class InferenceLoop:
    def __init__(
        self,
        frames: LatestFrames,
        camera_ids: list[str],
        detector: Detector,
        settings: ModelSettings,
        on_result: Callable[[Frame, list[Detection], float], None],
    ) -> None:
        self.frames, self.camera_ids, self.detector = frames, camera_ids, detector
        self.settings, self.on_result = settings, on_result
        self.inference_ms: deque[float] = deque(maxlen=100_000)  # per picture
        self.done: Counter[str] = Counter()
        self.stale = 0
        self.started = time.monotonic()
        self._turn = 0

    def due(self) -> list[Frame]:
        n = len(self.camera_ids)
        order = [self.camera_ids[(self._turn + k) % n] for k in range(n)]
        self._turn = (self._turn + 1) % max(n, 1)
        now, out = time.monotonic(), []
        for camera_id in order:
            frame = self.frames.take(camera_id)
            if frame is None:
                continue
            if now - frame.received > self.settings.max_frame_age_s:
                self.stale += 1
                continue
            out.append(frame)
        return out

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        with ThreadPoolExecutor(1, thread_name_prefix="inference") as pool:
            while True:
                due = self.due()
                if not due:
                    await asyncio.sleep(POLL_S)
                    continue
                size = self.settings.batch_size
                for start in range(0, len(due), size):
                    batch = due[start : start + size]
                    began = time.perf_counter()
                    results = await loop.run_in_executor(
                        pool, self.detector.predict, [f.image for f in batch]
                    )
                    per_picture = (time.perf_counter() - began) * 1000 / len(batch)
                    for frame, detections in zip(batch, results, strict=True):
                        self.inference_ms.append(per_picture)
                        self.done[frame.camera_id] += 1
                        try:
                            self.on_result(frame, detections, per_picture)
                        except Exception:  # a sink problem must not stop the analysis
                            log.exception("%s: result handling failed", frame.camera_id)

    def stats(self) -> dict:
        ms = np.array(self.inference_ms) if self.inference_ms else None
        elapsed = time.monotonic() - self.started
        return {
            "analysed": sum(self.done.values()),
            "hz": {c: round(n / elapsed, 2) for c, n in self.done.items()},
            "inference_ms_p50": round(float(np.percentile(ms, 50)), 1) if ms is not None else None,
            "inference_ms_p95": round(float(np.percentile(ms, 95)), 1) if ms is not None else None,
            "stale_dropped": self.stale,
        }
