"""Latest-frame slots: one picture per camera, so memory does not depend on the consumer."""

from dataclasses import dataclass
from datetime import datetime

import numpy as np


@dataclass(frozen=True)
class Frame:
    camera_id: str
    captured_at: datetime  # UTC, time of arrival
    received: float  # monotonic, for ages
    seq: int
    image: np.ndarray


class LatestFrames:
    def __init__(self) -> None:
        self._frames: dict[str, Frame] = {}
        self._taken: dict[str, int] = {}
        self._seq: dict[str, int] = {}
        self.overwritten = 0  # pictures replaced before anybody read them

    def put(
        self, camera_id: str, captured_at: datetime, received: float, image: np.ndarray
    ) -> Frame:
        old = self._frames.get(camera_id)
        if old and self._taken.get(camera_id, 0) < old.seq:
            self.overwritten += 1
        seq = self._seq[camera_id] = self._seq.get(camera_id, 0) + 1
        frame = self._frames[camera_id] = Frame(camera_id, captured_at, received, seq, image)
        return frame

    def take(self, camera_id: str) -> Frame | None:
        """The newest picture if nobody has taken it yet."""
        frame = self._frames.get(camera_id)
        if frame is None or self._taken.get(camera_id, 0) >= frame.seq:
            return None
        self._taken[camera_id] = frame.seq
        return frame

    def peek(self, camera_id: str) -> Frame | None:
        return self._frames.get(camera_id)

    def drop(self, camera_id: str) -> None:
        """Forget the picture of a camera that went away, so nobody works on an old one."""
        self._frames.pop(camera_id, None)

    def __len__(self) -> int:
        return len(self._frames)
