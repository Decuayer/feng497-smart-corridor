"""Tracker + count lines + bins for one persistent-stream camera, live or offline."""

from __future__ import annotations

import cv2
import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from corridor_edge.detect.detector import Detection
from corridor_edge.roi.models import Roi

from .bins import FlowBins, LaneSample
from .counter import Crossing, LineCounter
from .tracker import Tracker, TrackerSettings


class FlowSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tracker: TrackerSettings = TrackerSettings()
    # A confirmed track whose anchor moved slower than this over the last second is stopped.
    # ASSUMPTION: 800 px wide pictures; about 1 m/s at mid-distance on tekel-meydani.
    stopped_speed_px_s: float = Field(12.0, gt=0)
    max_gap_s: float = Field(1.5, gt=0, description="longer without a picture = a gap")
    min_coverage: float = Field(0.5, gt=0, le=1)
    margin_px: float = Field(6.0, ge=0)
    spacing_m: float = Field(7.5, gt=0, description="queue = stopped x spacing (no homography)")


class FlowEngine:
    def __init__(self, roi: Roi, settings: FlowSettings | None = None) -> None:
        if not roi.count_lines:
            raise ValueError(f"{roi.camera_id}: the ROI has no count_lines")
        self.roi, self.settings = roi, settings or FlowSettings()
        s = self.settings
        self.tracker = Tracker(s.tracker)
        self.counter = LineCounter(
            roi.count_lines, roi.image_size, min_hits=s.tracker.min_hits, margin_px=s.margin_px
        )
        lanes = [lane.id for lane in roi.lanes]
        common = dict(max_gap_s=s.max_gap_s, min_coverage=s.min_coverage, spacing_m=s.spacing_m)
        self.bins = {60: FlowBins(lanes, 60, **common), 300: FlowBins(lanes, 300, **common)}
        self.crossings: list[Crossing] = []
        self._size: tuple[int, int] | None = None
        self._polygons: dict[str, np.ndarray] = {}
        self.frames = 0
        self.gaps = 0
        self.samples: dict[str, LaneSample] = {}  # of the latest picture

    def _fit(self, width: int, height: int) -> None:
        if self._size == (width, height):
            return
        self._size = (width, height)
        sx, sy = width / self.roi.image_size[0], height / self.roi.image_size[1]
        self._polygons = {
            lane.id: np.array([(x * sx, y * sy) for x, y in lane.polygon], np.float32)
            for lane in self.roi.lanes
        }
        self.counter.fit(width, height)

    def lane_of(self, point: tuple[float, float]) -> str | None:
        for lane_id, polygon in self._polygons.items():
            if cv2.pointPolygonTest(polygon, point, False) >= 0:
                return lane_id
        return None

    def gap(self) -> None:
        """A reconnect: tracks reset, no time is counted until the next picture."""
        ended = self.tracker.reset()
        self.counter.forget(ended)
        self.counter.reset()
        for b in self.bins.values():
            b.gap()
        self.gaps += 1

    def process(
        self, detections: list[Detection], t: float, width: int, height: int
    ) -> list[Crossing]:
        """One analysed picture (time t in UNIX seconds). Returns the new crossings."""
        self._fit(width, height)
        self.frames += 1
        tracks = self.tracker.update(detections, t)
        self.counter.forget(self.tracker.removed)
        new = self.counter.update(tracks)
        self.crossings.extend(new)
        samples = {lane.id: LaneSample(0, 0) for lane in self.roi.lanes}
        for tr in self.tracker.confirmed():
            if tr.t != t:  # not seen in this picture
                continue
            lane = self.lane_of(tr.path[-1][1])
            if lane is None:
                continue
            samples[lane].present += 1
            speed = tr.speed_px_s()
            if speed is not None and speed < self.settings.stopped_speed_px_s:
                samples[lane].stopped += 1
        self.samples = samples
        for b in self.bins.values():
            b.frame(t, samples)
            for c in new:
                b.crossing(c)
        return new

    def rows(self, bin_s: int) -> list[dict]:
        return self.bins[bin_s].rows(self.roi.camera_id)

    def completed(self, t: float) -> list[dict]:
        """Live use: the `flow` blocks (camera_observation, DRAFT) of every bin that ended
        before time t, each once, 5-minute bins first. Emitted bins are dropped, so memory
        stays bounded; do not mix with `rows()` (the recorder's end-of-session export)."""
        out = []
        for bin_s in (300, 60):
            fb = self.bins[bin_s]
            current = (t // bin_s) * bin_s
            done = {s: b for s, b in fb.bins.items() if s < current}
            if not done:
                continue
            keep = {s: b for s, b in fb.bins.items() if s >= current}
            fb.bins = done
            rows = fb.rows(self.roi.camera_id)
            fb.bins = keep
            out += [contract_block(r) for r in rows if r["frames"] > 0]
        return out


def contract_block(row: dict) -> dict:
    """A FlowBins row -> the `flow` block of camera_observation (DRAFT v0.2)."""
    w = int(row["bin_s"])
    return {
        "method": "tracking_count_line",
        "window_s": w,
        "bin_start": row["bin_start"],
        "observed_s": min(float(row["observed_s"]), float(w)),
        "coverage": min(float(row["coverage"]), 1.0),
        "gaps": int(row["gaps"]),
        "lanes": [
            {
                "lane_id": lane["id"],
                "inbound": lane["inbound"],
                "outbound": lane["outbound"],
                "inbound_by_class": lane["inbound_by_class"],
                "flow_veh_h": lane["flow_veh_h"],
                "mean_queue_m": lane["mean_queue_m"],
            }
            for lane in row["lanes"]
        ][:32],
    }
