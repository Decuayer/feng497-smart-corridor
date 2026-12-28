"""Lane counts, stopped vehicles and queue length.

APPROXIMATE by design. At 2 pictures per second (and much less for snapshot cameras) there is
no real tracking: a vehicle counts as stopped when a box of the same class overlapped it (IoU)
in the previous analysed picture, at most `max_gap_s` earlier. Slow traffic can look stopped;
a vehicle hidden by another one is missed. Without an analysed picture within `max_gap_s`
before this one (the first picture of a stream or of a snapshot visit), "stopped" cannot be
estimated: it is None (null in the message), never 0.
"""

from dataclasses import dataclass

import cv2
import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from corridor_edge.detect.detector import Detection

from .models import Point, Roi


class QueueSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stopped_iou: float = Field(0.6, gt=0, le=1, description="overlap that means 'did not move'")
    max_gap_s: float = Field(3.0, gt=0, description="older pictures say nothing about stopping")
    # ASSUMPTION: average car length plus gap in a queue, used without a homography.
    spacing_m: float = Field(7.5, gt=0)


def iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def still(d: Detection, earlier: list[Detection], min_iou: float) -> bool:
    """A box of the same class overlapped this one in the earlier picture."""
    return any(o.cls == d.cls and iou(o.xyxy, d.xyxy) >= min_iou for o in earlier)


def stopped_total(
    detections: list[Detection],
    earlier: list[Detection] | None,
    gap_s: float | None,
    settings: QueueSettings,
) -> int | None:
    """Vehicles of the whole picture that did not move since `earlier` (`gap_s` before), or
    None when there is no earlier picture within max_gap_s: unknown, never 0."""
    if earlier is None or gap_s is None or not 0 <= gap_s <= settings.max_gap_s:
        return None
    return sum(still(d, earlier, settings.stopped_iou) for d in detections)


def anchor(d: Detection) -> Point:
    """Bottom centre of the box: where the vehicle touches the road."""
    x1, _, x2, y2 = d.xyxy
    return ((x1 + x2) / 2, y2)


def point_to_segment(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    ab = b - a
    t = 0.0 if not ab.any() else float(np.clip(np.dot(p - a, ab) / np.dot(ab, ab), 0, 1))
    return float(np.linalg.norm(p - (a + t * ab)))


@dataclass
class Previous:
    at: float
    detections: list[Detection]


class LaneEstimator:
    """One per camera. `estimate()` must be called with pictures in time order."""

    def __init__(self, roi: Roi, settings: QueueSettings) -> None:
        self.roi, self.settings = roi, settings
        self._size: tuple[int, int] | None = None
        self._previous: Previous | None = None

    def _fit(self, width: int, height: int) -> None:
        """Scale the drawn coordinates to the size of the analysed pictures."""
        if self._size == (width, height):
            return
        self._size = (width, height)
        sx, sy = width / self.roi.image_size[0], height / self.roi.image_size[1]

        def scale(points: list[Point]) -> np.ndarray:
            return np.array([(x * sx, y * sy) for x, y in points], np.float32)

        self._polygons = {lane.id: scale(lane.polygon) for lane in self.roi.lanes}
        self._to_ground = None
        if self.roi.homography:
            h = self.roi.homography
            self._to_ground = cv2.getPerspectiveTransform(
                scale(h.image), np.array(h.ground_m, np.float32)
            )
        self._stop = scale(self.roi.stop_line) if self.roi.stop_line else None

    @property
    def polygons(self) -> dict[str, np.ndarray]:
        """Lane polygons in pixels of the last analysed picture."""
        return self._polygons if self._size else {}

    def _ground(self, points: np.ndarray) -> np.ndarray:
        return cv2.perspectiveTransform(points.reshape(-1, 1, 2), self._to_ground).reshape(-1, 2)

    def lane_of(self, d: Detection) -> str | None:
        point = anchor(d)
        for lane_id, polygon in self._polygons.items():
            if cv2.pointPolygonTest(polygon, point, False) >= 0:
                return lane_id
        return None

    def comparable(self, at: float) -> bool:
        """Is there an earlier analysed picture to compare with?"""
        p = self._previous
        return p is not None and 0 <= at - p.at <= self.settings.max_gap_s

    def _stopped(self, d: Detection, at: float) -> bool:
        return still(d, self._previous.detections, self.settings.stopped_iou)

    def _queue_m(self, stopped: list[Detection]) -> tuple[float, str]:
        if not stopped:
            return 0.0, self.method
        if self.method == "homography":
            stop = self._ground(self._stop)
            ground = self._ground(np.array([anchor(d) for d in stopped], np.float32))
            return max(point_to_segment(g, stop[0], stop[1]) for g in ground), self.method
        return len(stopped) * self.settings.spacing_m, self.method

    @property
    def method(self) -> str:
        if self.roi.homography and self.roi.stop_line:
            return "homography"
        return "count_x_spacing"

    def estimate(
        self, detections: list[Detection], width: int, height: int, at: float
    ) -> list[dict]:
        """One entry per lane. `at` = monotonic time of the picture."""
        self._fit(width, height)
        per_lane: dict[str, list[Detection]] = {lane.id: [] for lane in self.roi.lanes}
        for d in detections:
            if (lane_id := self.lane_of(d)) is not None:
                per_lane[lane_id].append(d)
        out = []
        known = self.comparable(at)
        for lane in self.roi.lanes:
            found = per_lane[lane.id]
            stopped = [d for d in found if self._stopped(d, at)] if known else []
            queue_m, method = self._queue_m(stopped)
            by_class: dict[str, int] = {}
            for d in found:
                by_class[d.cls] = by_class.get(d.cls, 0) + 1
            out.append(
                {
                    "id": lane.id,
                    "approach": lane.approach,
                    "direction": lane.direction,
                    "count": len(found),
                    "by_class": by_class,
                    "stopped": len(stopped) if known else None,
                    "queue_m": round(queue_m, 1) if known else None,
                    "queue_method": method,
                }
            )
        self._previous = Previous(at, detections)
        return out
