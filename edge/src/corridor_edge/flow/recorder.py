"""Live flow recording of one persistent-stream camera (`corridor_edge record-flows`).

Saves the analysed pictures (6-10 per second, gitignored) with an index, so that tracking and
counting can be run and re-run offline (`corridor_edge flows`) on exactly the pictures that the
hand count (ground truth) uses. Optionally counts live as well (`--count`).

Output, all local and gitignored, `data/raw/tekel_flows/<session>/`:

* `frames/<seq>.jpg` every analysed picture; `index.jsonl` one line per picture: `seq`, `t`
  (UNIX s, arrival), `file`, `connection` (number of the stream connection: a new number = a
  reconnect, i.e. a gap), `width`, `height`;
* `session.json` start, end, minutes, stop reason, drops, pictures, dropped writes.

The pictures show people and number plates and the stream licence is unconfirmed: never commit
or share them (ADR 0006).
"""

from __future__ import annotations

import asyncio
import json
import logging
import queue
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from corridor_edge.ingest.slots import Frame, LatestFrames

log = logging.getLogger("corridor_edge.flow")


class TapFrames(LatestFrames):
    """Latest-frame slots that also hand every new picture to a callback."""

    def __init__(self, on_frame) -> None:
        super().__init__()
        self.on_frame = on_frame

    def put(self, camera_id, captured_at, received, image) -> Frame:
        frame = super().put(camera_id, captured_at, received, image)
        self.on_frame(frame)
        return frame


class FrameWriter:
    """Writes pictures and index lines in its own thread, through a bounded queue."""

    def __init__(self, directory: Path, quality: int = 85, max_queue: int = 64) -> None:
        self.directory = directory
        self.frames_dir = directory / "frames"
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        self.quality = quality
        self._queue: queue.Queue = queue.Queue(maxsize=max_queue)
        self.saved = self.dropped = 0
        self._index = (directory / "index.jsonl").open("a", encoding="utf-8")
        self._thread = threading.Thread(target=self._work, name="frame-writer", daemon=True)
        self._thread.start()

    def submit(self, seq: int, t: float, connection: int, image: np.ndarray) -> None:
        try:
            self._queue.put_nowait((seq, t, connection, image))
        except queue.Full:
            self.dropped += 1

    def _work(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            seq, t, connection, image = item
            try:
                ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, self.quality])
                if not ok:
                    raise OSError("JPEG encoding failed")
                name = f"{seq:07d}.jpg"
                (self.frames_dir / name).write_bytes(jpeg.tobytes())
                line = {
                    "seq": seq,
                    "t": round(t, 3),
                    "file": f"frames/{name}",
                    "connection": connection,
                    "width": int(image.shape[1]),
                    "height": int(image.shape[0]),
                }
                self._index.write(json.dumps(line) + "\n")
                self._index.flush()
                self.saved += 1
            except OSError:
                log.exception("could not save picture %s", seq)

    def close(self) -> None:
        self._queue.put(None)
        self._thread.join(timeout=30)
        self._index.close()


class FlowRecording:
    """Runs a Supervisor (one persistent stream) and records its pictures until `stop`, the
    gate trips, or the camera answers 403/429."""

    def __init__(self, supervisor, writer: FrameWriter, camera_id: str) -> None:
        self.supervisor, self.writer, self.camera_id = supervisor, writer, camera_id
        self.settings = supervisor.settings
        self.stop_reason: str | None = None
        self.seq = 0
        supervisor.frames = TapFrames(self._on_frame)

    def _task(self):
        return next(c for c in self.supervisor.cameras if c.source.id == self.camera_id)

    def _on_frame(self, frame: Frame) -> None:
        if frame.camera_id != self.camera_id:
            return
        self.seq += 1
        t = frame.captured_at.timestamp()
        self.writer.submit(self.seq, t, self._task().connections, frame.image)

    async def _watch(self, stop: asyncio.Event) -> None:
        task = self._task()
        while not stop.is_set():
            reason = task.health.reason or ""
            if reason.startswith("status_4"):
                self.stop_reason = f"camera answered {reason}"
                stop.set()
                return
            await asyncio.sleep(0.5)

    async def run(self, stop: asyncio.Event) -> None:
        watcher = asyncio.create_task(self._watch(stop))
        try:
            await self.supervisor.run(stop)
        finally:
            watcher.cancel()
            if self.supervisor.gate.trip_reason:
                self.stop_reason = f"server guard: {self.supervisor.gate.trip_reason}"


def write_session(directory: Path, data: dict) -> None:
    path = directory / "session.json"
    old = json.loads(path.read_text("utf-8")) if path.exists() else {}
    old.update(data)
    path.write_text(json.dumps(old, indent=2, ensure_ascii=False) + "\n", "utf-8")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def wall_minutes(start: float) -> float:
    return (time.time() - start) / 60
