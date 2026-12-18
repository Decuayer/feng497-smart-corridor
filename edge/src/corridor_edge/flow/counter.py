"""Virtual count lines: a vehicle counts once when its track crosses the line.

A count line belongs to one ROI lane and is drawn in the coordinates of the ROI picture
(`configs/roi/<camera_id>.yaml`, `count_lines`). The track's anchor (bottom centre of its box)
must move from one side of the line to the other between two matches, and the move must cut
the line segment (extended by `margin_px` at both ends).

Direction: walking along the line from point 1 to point 2 on the picture, the *positive* side
is on the right hand (picture y grows downwards). `inbound` names the side a vehicle ends on
when it drives towards the intersection. Crossings the other way are counted separately as
`outbound` (a check of the line's direction, and of wrong-way or turning vehicles).

Rules against double counting:

* one count per track and line, whatever happens later;
* a crossing of an unconfirmed track is kept as pending and counted (with its own time) as
  soon as the track is confirmed (`min_hits`); it is dropped if the track ends before that;
* after a reconnect the tracker is reset; a vehicle that crosses during the gap is missed (the
  gap is reported, see bins.py), and it cannot be counted twice because it crosses only once.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from .tracker import Track


class CountLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    lane: str = Field(description="ROI lane id the line belongs to")
    points: tuple[tuple[float, float], tuple[float, float]]
    inbound: Literal["positive", "negative"]
    description: str = ""


@dataclass(frozen=True)
class Crossing:
    line_id: str
    lane: str
    track_id: int
    cls: str
    t: float
    direction: Literal["inbound", "outbound"]
    point: tuple[float, float]


def side(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    d, q = b - a, p - a
    return float(d[0] * q[1] - d[1] * q[0])


def segments_cross(p: np.ndarray, q: np.ndarray, a: np.ndarray, b: np.ndarray) -> bool:
    """Does the move p -> q cut the segment a-b? (Endpoints on the line count.)"""
    d1, d2 = side(p, a, b), side(q, a, b)
    d3, d4 = side(a, p, q), side(b, p, q)
    return d1 * d2 <= 0 and d3 * d4 <= 0 and not (d1 == 0 and d2 == 0)


class LineCounter:
    """One per camera. Lines are scaled from the ROI picture size to the analysed size."""

    def __init__(
        self,
        lines: list[CountLine],
        drawn_size: tuple[int, int],
        min_hits: int = 3,
        margin_px: float = 6.0,
    ) -> None:
        self.lines, self.drawn_size = lines, drawn_size
        self.min_hits, self.margin_px = min_hits, margin_px
        self._size: tuple[int, int] | None = None
        self._scaled: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self.counted: set[tuple[int, str]] = set()  # (track id, line id)
        self.pending: dict[tuple[int, str], Crossing] = {}
        self._last_index: dict[int, int] = {}  # track id -> index of the last path point used

    def fit(self, width: int, height: int) -> None:
        if self._size == (width, height):
            return
        self._size = (width, height)
        sx, sy = width / self.drawn_size[0], height / self.drawn_size[1]
        for line in self.lines:
            a = np.array([line.points[0][0] * sx, line.points[0][1] * sy])
            b = np.array([line.points[1][0] * sx, line.points[1][1] * sy])
            u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
            self._scaled[line.id] = (a - u * self.margin_px, b + u * self.margin_px)

    def scaled(self) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        return self._scaled

    def reset(self) -> None:
        """A reconnect: pending crossings of the old tracks are dropped (never confirmed)."""
        self.pending.clear()
        self._last_index.clear()

    def update(self, tracks: list[Track]) -> list[Crossing]:
        """Call after every tracker update. Returns the crossings counted now."""
        out: list[Crossing] = []
        for tr in tracks:
            start = self._last_index.get(tr.id, 0)
            for i in range(max(start, 1), len(tr.path)):
                (_, p0), (t1, p1) = tr.path[i - 1], tr.path[i]
                for line in self.lines:
                    key = (tr.id, line.id)
                    if key in self.counted or key in self.pending:
                        continue
                    a, b = self._scaled[line.id]
                    p, q = np.array(p0), np.array(p1)
                    if not segments_cross(p, q, a, b):
                        continue
                    s_end = side(q, a, b)
                    if s_end == 0:
                        s_end = -side(p, a, b)
                    ends_positive = s_end > 0
                    inbound = ends_positive == (line.inbound == "positive")
                    self.pending[key] = Crossing(
                        line.id,
                        line.lane,
                        tr.id,
                        tr.cls,
                        t1,
                        "inbound" if inbound else "outbound",
                        (float(q[0]), float(q[1])),
                    )
            self._last_index[tr.id] = len(tr.path)
            if tr.hits >= self.min_hits:
                for key in [k for k in self.pending if k[0] == tr.id]:
                    c = self.pending.pop(key)
                    # the class at confirmation time is better than at the first sighting
                    out.append(
                        Crossing(c.line_id, c.lane, c.track_id, tr.cls, c.t, c.direction, c.point)
                    )
                    self.counted.add(key)
        return out

    def forget(self, ended: list[Track]) -> None:
        """Tracks that ended: their pending crossings were never confirmed."""
        for tr in ended:
            for key in [k for k in self.pending if k[0] == tr.id]:
                del self.pending[key]
            self._last_index.pop(tr.id, None)
