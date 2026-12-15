"""Which snapshot camera comes next: a fair, priority-weighted rotation (stride scheduling).

Every camera has a weight (tier weight, much less on probation). Each visit moves its "pass" on
by 1/weight; the eligible camera with the smallest pass goes next. So over time camera i gets a
share w_i / sum(w) of the visits, and nobody starves. A camera is eligible when it was not
visited during the last `min_interval_s` and its `not_before` (backoff, daily re-probe) is over.
Pure logic with an injected clock: tested without any network.
"""

from __future__ import annotations

import statistics
from collections import deque
from dataclasses import dataclass, field


@dataclass
class Slot:
    id: str
    weight: float
    probation: bool = False
    pass_: float = 0.0
    not_before: float = 0.0
    last_visit: float | None = None  # start of the last visit, successful or not
    last_success: float | None = None
    visits: int = 0
    successes: int = 0
    failures: int = 0
    gaps: deque = field(default_factory=lambda: deque(maxlen=20))  # between successes

    @property
    def achieved_interval_s(self) -> float | None:
        return round(statistics.median(self.gaps), 1) if self.gaps else None


class Rotation:
    def __init__(
        self,
        weights: dict[str, float],
        min_interval_s: float,
        reprobe_every_s: float,
        probation: set[str] | None = None,
        probation_weight: float = 0.25,
    ) -> None:
        self.min_interval_s, self.reprobe_every_s = min_interval_s, reprobe_every_s
        self.probation_weight = probation_weight
        self.slots: dict[str, Slot] = {}
        for cid in sorted(weights):
            on = bool(probation and cid in probation)
            self.slots[cid] = Slot(cid, probation_weight if on else weights[cid], on)
        self._weights = dict(weights)

    def eligible_at(self, slot: Slot) -> float:
        at = slot.not_before
        if slot.last_visit is not None:
            at = max(at, slot.last_visit + self.min_interval_s)
        return at

    def next_due_in(self, now: float) -> float | None:
        """Seconds until some camera may be visited (0 = now); None without cameras."""
        if not self.slots:
            return None
        return max(0.0, min(self.eligible_at(s) for s in self.slots.values()) - now)

    def pick(self, now: float) -> str | None:
        """The camera to visit now, or None if nobody is eligible. Marks the visit started."""
        ready = [s for s in self.slots.values() if self.eligible_at(s) <= now]
        if not ready:
            return None
        slot = min(ready, key=lambda s: (s.pass_, -s.weight, s.id))
        # A camera that waited long (backoff) must not catch up with a burst of visits.
        floor = min(s.pass_ for s in ready)
        slot.pass_ = max(slot.pass_, floor) + 1.0 / slot.weight
        slot.last_visit = now
        slot.visits += 1
        return slot.id

    def done(self, camera_id: str, now: float, ok: bool, wait_s: float = 0.0) -> None:
        """A visit ended. `wait_s`: earliest next try (backoff after a failure)."""
        slot = self.slots[camera_id]
        if ok:
            if slot.last_success is not None:
                slot.gaps.append(now - slot.last_success)
            slot.last_success = now
            slot.successes += 1
            if slot.probation:  # it answered: a normal camera from now on
                slot.probation = False
                slot.weight = self._weights[camera_id]
        else:
            slot.failures += 1
        wait = wait_s
        if slot.probation:  # still silent: once per reprobe_every_s
            wait = max(wait, self.reprobe_every_s)
        slot.not_before = max(slot.not_before, now + wait)

    def hold(self, camera_id: str, until: float) -> None:
        """Do not visit before `until` (e.g. disabled by evidence)."""
        slot = self.slots[camera_id]
        slot.not_before = max(slot.not_before, until)

    def report(self) -> dict:
        achieved = [s.achieved_interval_s for s in self.slots.values() if s.achieved_interval_s]
        return {
            "cameras": len(self.slots),
            "on_probation": sum(s.probation for s in self.slots.values()),
            "visits": sum(s.visits for s in self.slots.values()),
            "successes": sum(s.successes for s in self.slots.values()),
            "failures": sum(s.failures for s in self.slots.values()),
            "achieved_interval_s_median": (
                round(statistics.median(achieved), 1) if achieved else None
            ),
        }
