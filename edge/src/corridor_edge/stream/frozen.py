"""Detects a camera that still answers but shows the same picture ("görüntü sabit")."""

import hashlib
from dataclasses import dataclass

import cv2
import numpy as np

THUMB_SIZE = (64, 36)


def signature(image: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, THUMB_SIZE, interpolation=cv2.INTER_AREA)


@dataclass
class FrozenDetector:
    """Frozen = no visible change for `window_s`, also when no frames arrive at all.

    Frames are compared with the last picture that differed, not with the previous frame: a slow
    change still counts as life, while the noise of one re-encoded picture does not.
    """

    window_s: float = 15.0
    eps: float = 0.5  # mean absolute difference, grey levels 0..255
    last_change: float | None = None
    max_diff: float = 0.0  # largest difference seen, for calibrating eps
    _sha1: bytes = b""
    _shape: tuple = ()
    _thumb: np.ndarray | None = None

    def update(self, now: float, jpeg: bytes, image: np.ndarray) -> None:
        sha1 = hashlib.sha1(jpeg, usedforsecurity=False).digest()
        if sha1 == self._sha1:
            return
        thumb = signature(image)
        # The servers send a small preview first; a new resolution starts a new comparison.
        if self._thumb is not None and image.shape == self._shape:
            diff = float(np.abs(thumb.astype(np.int16) - self._thumb.astype(np.int16)).mean())
            self.max_diff = max(self.max_diff, diff)
            if diff < self.eps:
                return
        self._sha1, self._shape, self._thumb, self.last_change = sha1, image.shape, thumb, now

    def static_s(self, now: float) -> float:
        return 0.0 if self.last_change is None else now - self.last_change

    def is_frozen(self, now: float) -> bool:
        return self.static_s(now) >= self.window_s
