"""Congestion-aware state and reward of S3 (MARL v2).

The queue reward R = -(alpha W + beta S) looks only at the agent's own approaches: an agent is
rewarded for pushing vehicles into a full street, which blocks the next junction. Here

    r = -w_p |P| - w_b B + w_t T

* P: pressure (PressLight, Wei et al. 2019): share of storage used on the approaches minus on
  the exits;
* B: share of exits that are full while their movement has green (spillback);
* T: vehicles that left the approaches during the interval / saturation flow.

The observation adds per phase: exit storage used, share of blocked exits and pressure; and the
mean approach storage of the neighbouring lights. Agents stay independent with shared weights and
neighbour features (ASSUMPTION): no central critic is needed at run time, so a light that loses
the central link still has everything it measures itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from corridor_ai.common.config import RewardConfig
from corridor_ai.control.topology import LaneCounts, Topology

JAM = 0.85
SATURATION_VEH_S = 0.5  # 1800 veh/h per lane


def extra_size(k_max: int) -> int:
    return 3 * k_max + 2


def neighbours(topology: Topology) -> dict[str, tuple[tuple[str, ...], tuple[str, ...]]]:
    """light -> (upstream lights, downstream lights), linked by shared lanes."""
    feeds: dict[str, set[str]] = {t: set() for t in topology.lights}
    stop_lines: dict[str, str] = {}
    for t, light in topology.lights.items():
        for m in light.movements:
            for ln in topology.approach[m.in_lane]:
                stop_lines[ln] = t
    for t, light in topology.lights.items():
        for m in light.movements:
            for ln in topology.exit_zone[m.out_lane]:
                other = stop_lines.get(ln)
                if other and other != t:
                    feeds[t].add(other)
    up: dict[str, set[str]] = {t: set() for t in topology.lights}
    for t, downs in feeds.items():
        for d in downs:
            up[d].add(t)
    return {t: (tuple(sorted(up[t])), tuple(sorted(feeds[t]))) for t in topology.lights}


class CongestionState:
    """Storage shares per light, shared by the observation and the reward."""

    def __init__(self, topology: Topology) -> None:
        self.topo = topology
        self.counts = LaneCounts(topology)
        self.near = neighbours(topology)

    def approach_share(self, sim, tls: str) -> float:
        lanes = {m.in_lane for m in self.topo.lights[tls].movements}
        return sum(self.counts.approach(sim, ln)[1] for ln in lanes) / max(len(lanes), 1)

    def exit_share(self, sim, tls: str) -> float:
        lanes = {m.out_lane for m in self.topo.lights[tls].movements}
        return sum(self.counts.exit(sim, ln)[1] for ln in lanes) / max(len(lanes), 1)

    def features(self, sim, tls: str, k_max: int) -> np.ndarray:
        used, blocked, press = (np.zeros(k_max, dtype=np.float32) for _ in range(3))
        for k, phase in enumerate(self.topo.lights[tls].by_phase[:k_max]):
            if not phase:
                continue
            outs = {m.out_lane for m, _ in phase}
            ins = {m.in_lane for m, _ in phase}
            used[k] = sum(self.counts.exit(sim, ln)[1] for ln in outs) / len(outs)
            blocked[k] = sum(self.counts.exit_blocked(sim, ln, JAM) for ln in outs) / len(outs)
            inflow = sum(self.counts.approach(sim, ln)[1] for ln in ins) / len(ins)
            press[k] = 0.5 + 0.5 * (inflow - used[k])  # [-1, 1] -> [0, 1]
        ups, downs = self.near[tls]

        def mean(ts: tuple[str, ...]) -> float:
            return sum(self.approach_share(sim, t) for t in ts) / len(ts) if ts else 0.0

        near = np.array([mean(ups), mean(downs)], dtype=np.float32)
        return np.clip(np.concatenate([used, blocked, press, near]), 0.0, 1.0)


@dataclass
class PressureReward:
    """Same interface as RewardAccumulator (observe_second / pop_reward)."""

    tls: str
    state: CongestionState
    cfg: RewardConfig
    sim: object = None
    blocked_s: float = 0.0
    served: int = 0
    seconds: int = 0
    _last: dict[str, set[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.lanes = sorted({m.in_lane for m in self.state.topo.lights[self.tls].movements})

    def observe_second(self, api) -> None:
        self.seconds += 1
        now = {ln: set(api.lane.getLastStepVehicleIDs(ln)) for ln in self.lanes}
        if self._last:
            here = set().union(*now.values())  # a lane change is not a departure
            self.served += sum(len(v - here) for v in self._last.values())
        self._last = now
        machine = self.sim.machines[self.tls]
        if machine.current_green is None:
            return
        green = self.state.topo.lights[self.tls].by_phase[machine.phase]
        outs = {m.out_lane for m, _ in green}
        if outs:
            full = sum(self.state.counts.exit_blocked(self.sim, ln, JAM) for ln in outs)
            self.blocked_s += full / len(outs)

    def pop_reward(self) -> tuple[float, dict[str, float]]:
        n = max(self.seconds, 1)
        p = abs(self.state.approach_share(self.sim, self.tls)
                - self.state.exit_share(self.sim, self.tls))  # fmt: skip
        b = self.blocked_s / n
        t = min(self.served / (n * SATURATION_VEH_S * max(len(self.lanes), 1)), 1.0)
        r = -self.cfg.w_pressure * p - self.cfg.w_spillback * b + self.cfg.w_throughput * t
        self.blocked_s, self.served, self.seconds = 0.0, 0, 0
        return float(r), {"pressure": p, "spillback": b, "throughput": t}
