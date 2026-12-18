"""Multi-object tracking for persistent-stream cameras.

A small ByteTrack-style tracker in plain numpy, so that it works with every detector backend
(PyTorch, ONNX Runtime, CoreML, TensorRT: they all return `Detection`s) and can be tested with
synthetic boxes. Design decision (ASSUMPTION, documented in docs/flow_counting.md): we do not
use Ultralytics' `model.track()`, because it ties tracking to one backend and to the AGPL
package, and the counting tests need a tracker without weights.

Per picture:

1. Every track predicts its box with a constant velocity (pixels per second).
2. Detections with `conf >= high_conf` are matched to the tracks first (score: IoU of the
   predicted box; a near miss within `center_gate` box diagonals still scores a little, which
   keeps fast vehicles near the camera at 6-10 Hz).
3. Low-confidence detections (`low_conf <= conf < high_conf`) may continue the tracks that are
   still unmatched (ByteTrack's second stage: partly hidden vehicles).
4. Unmatched high-confidence detections start new tracks. A track is *confirmed* after
   `min_hits` matches and is removed after `max_lost_s` without one.

The class of a track is the most frequent class of its detections.
"""

from __future__ import annotations

import itertools
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from corridor_edge.detect.detector import Detection

Box = np.ndarray  # float64 [x1, y1, x2, y2]


class TrackerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    high_conf: float = Field(0.4, gt=0, lt=1)
    low_conf: float = Field(0.15, gt=0, lt=1)
    match_iou: float = Field(0.15, ge=0, le=1, description="IoU that counts as the same vehicle")
    center_gate: float = Field(0.8, ge=0, description="near miss: centre distance / box diagonal")
    max_lost_s: float = Field(1.2, gt=0, description="a track without a match is kept this long")
    min_hits: int = Field(3, ge=1, description="matches before a track counts as a vehicle")
    velocity_smoothing: float = Field(0.5, ge=0, lt=1, description="weight of the old velocity")


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU of every box in a (n, 4) with every box in b (m, 4)."""
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0, inter / np.where(union > 0, union, 1), 0.0)


def anchor_of(box: Box) -> tuple[float, float]:
    """Bottom centre: where the vehicle touches the road (as in roi.queue.anchor)."""
    return (float(box[0] + box[2]) / 2, float(box[3]))


@dataclass
class Track:
    id: int
    box: Box
    t: float  # time of the last match (seconds, any monotonic clock)
    conf: float
    velocity: np.ndarray = field(default_factory=lambda: np.zeros(4))
    hits: int = 1
    classes: Counter = field(default_factory=Counter)
    # (time, anchor) of every match, for line crossings and speed
    path: list[tuple[float, tuple[float, float]]] = field(default_factory=list)
    first_t: float = 0.0

    def predict(self, t: float) -> Box:
        return self.box + self.velocity * max(0.0, t - self.t)

    @property
    def cls(self) -> str:
        return self.classes.most_common(1)[0][0] if self.classes else "car"

    def speed_px_s(self, window_s: float = 1.0) -> float | None:
        """Mean anchor speed over the last `window_s` (None with fewer than two points)."""
        if len(self.path) < 2:
            return None
        t_end = self.path[-1][0]
        old = next((p for p in self.path if p[0] >= t_end - window_s), self.path[0])
        dt = t_end - old[0]
        if dt <= 0:
            return None
        dx = self.path[-1][1][0] - old[1][0]
        dy = self.path[-1][1][1] - old[1][1]
        return float(np.hypot(dx, dy) / dt)


class Tracker:
    def __init__(self, settings: TrackerSettings | None = None) -> None:
        self.settings = settings or TrackerSettings()
        self.tracks: list[Track] = []
        self._ids = itertools.count(1)
        self.removed: list[Track] = []  # tracks that ended since the last call (for counting)

    def reset(self) -> list[Track]:
        """Forget every track (a reconnect: the same vehicle must not be matched across the
        gap). Returns the tracks that ended."""
        ended, self.tracks = self.tracks, []
        return ended

    def _scores(self, tracks: list[Track], boxes: np.ndarray, t: float) -> np.ndarray:
        if not tracks or len(boxes) == 0:
            return np.zeros((len(tracks), len(boxes)))
        predicted = np.array([tr.predict(t) for tr in tracks])
        scores = iou_matrix(predicted, boxes)
        s = self.settings
        pc = (predicted[:, :2] + predicted[:, 2:]) / 2
        dc = (boxes[:, :2] + boxes[:, 2:]) / 2
        dist = np.linalg.norm(pc[:, None, :] - dc[None, :, :], axis=2)
        diag = np.hypot(predicted[:, 2] - predicted[:, 0], predicted[:, 3] - predicted[:, 1])
        gate = np.maximum(s.center_gate * diag, 1.0)[:, None]
        near = np.clip(1 - dist / gate, 0, None) * s.match_iou * 0.99  # below a real IoU match
        return np.where(scores >= s.match_iou, scores, near)

    @staticmethod
    def _greedy(scores: np.ndarray) -> list[tuple[int, int]]:
        pairs = []
        if scores.size == 0:
            return pairs
        used_r, used_c = set(), set()
        order = np.dstack(np.unravel_index(np.argsort(-scores, axis=None), scores.shape))[0]
        for r, c in order:
            if scores[r, c] <= 0:
                break
            if r in used_r or c in used_c:
                continue
            used_r.add(r)
            used_c.add(c)
            pairs.append((int(r), int(c)))
        return pairs

    def _match(self, track: Track, det: Detection, t: float) -> None:
        s = self.settings
        box = np.array(det.xyxy, dtype=float)
        dt = t - track.t
        if dt > 0:
            v = (box - track.box) / dt
            track.velocity = s.velocity_smoothing * track.velocity + (1 - s.velocity_smoothing) * v
        track.box, track.t, track.conf = box, t, det.conf
        track.hits += 1
        track.classes[det.cls] += 1
        track.path.append((t, anchor_of(box)))

    def update(self, detections: list[Detection], t: float) -> list[Track]:
        """One analysed picture at time `t`. Returns the live tracks (confirmed or not)."""
        s = self.settings
        high = [d for d in detections if d.conf >= s.high_conf]
        low = [d for d in detections if s.low_conf <= d.conf < s.high_conf]
        unmatched = list(range(len(self.tracks)))
        hb = np.array([d.xyxy for d in high], dtype=float).reshape(-1, 4)
        pairs = self._greedy(self._scores(self.tracks, hb, t))
        used_high = set()
        for r, c in pairs:
            self._match(self.tracks[r], high[c], t)
            unmatched.remove(r)
            used_high.add(c)
        if low and unmatched:
            rest = [self.tracks[i] for i in unmatched]
            lb = np.array([d.xyxy for d in low], dtype=float).reshape(-1, 4)
            for r, c in self._greedy(self._scores(rest, lb, t)):
                self._match(rest[r], low[c], t)
                unmatched.remove(self.tracks.index(rest[r]))
        for c, det in enumerate(high):
            if c in used_high:
                continue
            box = np.array(det.xyxy, dtype=float)
            track = Track(next(self._ids), box, t, det.conf, first_t=t)
            track.classes[det.cls] += 1
            track.path.append((t, anchor_of(box)))
            self.tracks.append(track)
        self.removed = [tr for tr in self.tracks if t - tr.t > s.max_lost_s]
        self.tracks = [tr for tr in self.tracks if t - tr.t <= s.max_lost_s]
        return self.tracks

    def confirmed(self) -> list[Track]:
        return [tr for tr in self.tracks if tr.hits >= self.settings.min_hits]
