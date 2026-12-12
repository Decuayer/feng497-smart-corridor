"""Saves one picture per camera every `every_s` seconds, with a metadata JSONL line each.

Output: data/raw/izum_frames/<camera_id>/<YYYY-MM-DD>/<camera_id>_<UTC time>_<seq>.jpg and
data/raw/izum_frames/metadata_<YYYY-MM-DD>.jsonl (gitignored). The pictures show people and
number plates and the stream licence is unconfirmed: never commit or share them.
"""

import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

from corridor_edge.ingest.config import Source
from corridor_edge.ingest.slots import Frame, LatestFrames

log = logging.getLogger("corridor_edge.record")


class Anonymizer(Protocol):
    """Hook that runs on every picture before it is written."""

    name: str

    def apply(self, image: np.ndarray) -> np.ndarray: ...


class NoBlur:
    name = "none"

    def apply(self, image: np.ndarray) -> np.ndarray:
        return image


class PlateFaceBlur:
    """TODO(Nihat): detect number plates and faces (e.g. a small YOLO trained on plates, or an
    OpenCV face detector) and blur them. Until then it refuses to run: a recording made with
    --blur-plates-faces must never silently contain unblurred pictures."""

    name = "plates_faces"

    def __init__(self) -> None:
        raise NotImplementedError(
            "--blur-plates-faces is an interface only so far (edge/src/corridor_edge/record/"
            "recorder.py, PlateFaceBlur); record without it, and keep the pictures local"
        )

    def apply(self, image: np.ndarray) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError


def make_anonymizer(blur: bool) -> Anonymizer:
    return PlateFaceBlur() if blur else NoBlur()


class Recorder:
    def __init__(
        self,
        frames: LatestFrames,
        sources: list[Source],
        directory: Path,
        every_s: float,
        anonymizer: Anonymizer | None = None,
        quality: int = 90,
    ) -> None:
        self.frames, self.sources, self.directory = frames, sources, directory
        self.every_s, self.quality = every_s, quality
        self.anonymizer = anonymizer or NoBlur()
        self._saved_at: dict[str, float] = {}
        self._saved_seq: dict[str, int] = {}
        self.saved = 0

    def due(self, now: float) -> list[tuple[Source, Frame]]:
        out = []
        for source in self.sources:
            frame = self.frames.peek(source.id)
            if frame is None or frame.seq == self._saved_seq.get(source.id):
                continue
            if now - self._saved_at.get(source.id, -1e12) < self.every_s:
                continue
            out.append((source, frame))
        return out

    def save(self, source: Source, frame: Frame) -> Path:
        image = self.anonymizer.apply(frame.image)
        ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, self.quality])
        if not ok:
            raise OSError("JPEG encoding failed")
        data = jpeg.tobytes()
        day = frame.captured_at.strftime("%Y-%m-%d")
        stamp = frame.captured_at.strftime("%Y%m%dT%H%M%S%fZ")[:-4] + "Z"
        path = self.directory / source.id / day / f"{source.id}_{stamp}_{frame.seq:06d}.jpg"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        meta = {
            "file": path.relative_to(self.directory).as_posix(),
            "camera_id": source.id,
            "camera_ids": source.camera_ids,
            "captured_at": frame.captured_at.isoformat(timespec="milliseconds"),
            "saved_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "width": int(image.shape[1]),
            "height": int(image.shape[0]),
            "jpeg_bytes": len(data),
            "sha1": hashlib.sha1(data).hexdigest(),
            "blur": self.anonymizer.name,
            "source": "live_izum",
            "note": "stream licence unconfirmed; may show people and plates; do not share",
        }
        with (self.directory / f"metadata_{day}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")
        return path

    async def run(self) -> None:
        while True:
            now = time.monotonic()
            for source, frame in self.due(now):
                self._saved_at[source.id], self._saved_seq[source.id] = now, frame.seq
                try:
                    await asyncio.to_thread(self.save, source, frame)
                    self.saved += 1
                except OSError:
                    log.exception("%s: could not save a picture", source.id)
            await asyncio.sleep(min(0.5, self.every_s / 4))
