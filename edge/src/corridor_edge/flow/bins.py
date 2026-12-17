"""Flow counts and queues in fixed time bins (1 and 5 minutes), per lane and class.

Times are UNIX seconds (UTC) of the pictures. A bin knows how long the camera was actually
observed: the time between two analysed pictures counts only when they are at most
`max_gap_s` apart. A reconnect (session rotation) therefore shows as a gap, and the flow is
`inbound count / observed seconds × 3600` veh/h. A bin observed for less than
`min_coverage` of its length gets `flow_veh_h: null` (too little to say), never 0.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .counter import Crossing


@dataclass
class LaneSample:
    present: int
    stopped: int


@dataclass
class _Bin:
    start: float
    observed_s: float = 0.0
    gaps: int = 0
    gap_s: float = 0.0
    frames: int = 0
    inbound: dict[str, dict[str, int]] = field(default_factory=lambda: defaultdict(dict))
    outbound: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    samples: dict[str, list[LaneSample]] = field(default_factory=lambda: defaultdict(list))


def iso(t: float) -> str:
    return (
        datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    )


class FlowBins:
    def __init__(
        self,
        lanes: list[str],
        bin_s: int,
        max_gap_s: float = 1.5,
        min_coverage: float = 0.5,
        spacing_m: float = 7.5,
    ) -> None:
        self.lanes, self.bin_s = lanes, bin_s
        self.max_gap_s, self.min_coverage, self.spacing_m = max_gap_s, min_coverage, spacing_m
        self.bins: dict[float, _Bin] = {}
        self._last_t: float | None = None

    def _bin(self, t: float) -> _Bin:
        start = math.floor(t / self.bin_s) * self.bin_s
        if start not in self.bins:
            self.bins[start] = _Bin(start)
        return self.bins[start]

    def _observe(self, t0: float, t1: float) -> None:
        """Add the observed interval [t0, t1) to the bins it covers."""
        while t0 < t1:
            b = self._bin(t0)
            end = min(t1, b.start + self.bin_s)
            b.observed_s += end - t0
            t0 = end

    def frame(self, t: float, lanes: dict[str, LaneSample]) -> None:
        """One analysed picture at time t."""
        if self._last_t is not None and t > self._last_t:
            gap = t - self._last_t
            if gap <= self.max_gap_s:
                self._observe(self._last_t, t)
            else:
                b = self._bin(t)
                b.gaps += 1
                b.gap_s += gap
        b = self._bin(t)
        b.frames += 1
        for lane_id, sample in lanes.items():
            b.samples[lane_id].append(sample)
        self._last_t = t

    def gap(self) -> None:
        """A known reconnect: the next picture must not count the time in between."""
        self._last_t = None

    def crossing(self, c: Crossing) -> None:
        b = self._bin(c.t)
        if c.direction == "inbound":
            b.inbound[c.lane][c.cls] = b.inbound[c.lane].get(c.cls, 0) + 1
        else:
            b.outbound[c.lane] += 1

    def rows(self, camera_id: str) -> list[dict]:
        out = []
        for start in sorted(self.bins):
            b = self.bins[start]
            usable = b.observed_s >= self.min_coverage * self.bin_s
            lanes = []
            for lane_id in self.lanes:
                by_class = dict(sorted(b.inbound.get(lane_id, {}).items()))
                total = sum(by_class.values())
                samples = b.samples.get(lane_id, [])
                stopped = [s.stopped for s in samples]
                lanes.append(
                    {
                        "id": lane_id,
                        "inbound_by_class": by_class,
                        "inbound": total,
                        "outbound": b.outbound.get(lane_id, 0),
                        "flow_veh_h": round(total / b.observed_s * 3600, 1) if usable else None,
                        "mean_present": (
                            round(sum(s.present for s in samples) / len(samples), 2)
                            if samples
                            else None
                        ),
                        "mean_stopped": round(sum(stopped) / len(stopped), 2) if stopped else None,
                        "max_stopped": max(stopped) if stopped else None,
                        "mean_queue_m": (
                            round(sum(stopped) / len(stopped) * self.spacing_m, 1)
                            if stopped
                            else None
                        ),
                    }
                )
            out.append(
                {
                    "camera_id": camera_id,
                    "bin_start": iso(start),
                    "bin_s": self.bin_s,
                    "observed_s": round(b.observed_s, 1),
                    "coverage": round(b.observed_s / self.bin_s, 3),
                    "gaps": b.gaps,
                    "gap_s": round(b.gap_s, 1),
                    "frames": b.frames,
                    "lanes": lanes,
                }
            )
        return out
