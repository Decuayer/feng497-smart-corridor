"""Robustness cases: broken or wrong detectors and a lost central link.

Only what the strategy sees changes; the simulation, the KPIs and the safety layer do not.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field


@dataclass
class SensorFaults:
    """`dropout`: share of the lanes whose detector is dead and reports 0 vehicles.
    `noise`: every reading is wrong by up to this share, new each second.
    `bias`: every lane counts wrong by a fixed share between -bias and +bias (a badly set camera).
    """

    dropout: float = 0.0
    noise: float = 0.0
    bias: float = 0.0
    seed: int = 0
    _lane: dict[str, tuple[bool, float]] = field(default_factory=dict, repr=False)
    _rng: random.Random = field(default_factory=random.Random, repr=False)

    def __post_init__(self) -> None:
        self._rng.seed(self.seed)

    def read(self, lane: str, true: int) -> int:
        if lane not in self._lane:
            rng = random.Random(f"{self.seed}:{lane}")  # same lanes for every strategy
            self._lane[lane] = (rng.random() < self.dropout, 1 + rng.uniform(-self.bias, self.bias))
        dead, factor = self._lane[lane]
        if dead:
            return 0
        if self.noise:
            factor *= 1 + self._rng.uniform(-self.noise, self.noise)
        return round(true * factor)


def with_faults(topology, faults: SensorFaults):
    """The topology as the strategy sees it: LaneCounts reads through `faults`."""
    seen = copy.copy(topology)
    object.__setattr__(seen, "faults", faults)
    return seen


class LinkLoss:
    """From `at_s` on (for `duration_s`) the centre is gone: every light runs the local adaptive
    Webster plan. Afterwards the strategy takes over again."""

    def __init__(self, parts: list, local, at_s: float, duration_s: float = float("inf")) -> None:
        self.parts, self.local = parts, local
        self.at_s, self.end_s = at_s, at_s + duration_s
        self.tls_ids = tuple(t for p in parts for t in p.tls_ids)

    def reset(self, sim) -> None:
        for p in (*self.parts, self.local):
            p.reset(sim)

    def act(self, sim) -> dict[str, int | None]:
        if self.at_s <= sim.time_s < self.end_s:
            return self.local.act(sim)
        out: dict[str, int | None] = {}
        for p in self.parts:
            out.update(p.act(sim))
        return out
