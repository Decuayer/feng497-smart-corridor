"""S1: capacity-aware max-pressure control with finite storage.

Pressure of a movement = share of storage used on the approach minus on the exit (normalised
by capacity, after Gregoire et al. 2014), times the waiting vehicles that can use it. A movement
into a full exit has no pressure: finite storage is what the original algorithm ignores.

* acyclic: after the minimum green, switch to the phase with the most pressure, if it beats the
  current one by `hysteresis` (a switch costs 4 s of yellow and all-red);
* cyclic: keep the program order; leave the phase as soon as the next one has more pressure.

A phase that waited longer than `max_red_s` is served next in both variants.
"""

from __future__ import annotations

from dataclasses import dataclass

from corridor_ai.control.topology import LaneCounts, Topology


@dataclass(frozen=True)
class MaxPressureParams:
    cyclic: bool = False
    decision_s: int = 5
    hysteresis: float = 0.15  # relative advantage needed to switch
    jam: float = 0.85  # exit storage share that counts as full
    max_red_s: int = 120


class MaxPressure:
    def __init__(self, models, topology: Topology, tls_ids, params: MaxPressureParams) -> None:
        self.models, self.topo, self.p = models, topology, params
        self.tls_ids = tuple(tls_ids)
        self.counts = LaneCounts(topology)

    def reset(self, sim) -> None:  # noqa: ARG002 - interface
        self.counts = LaneCounts(self.topo)

    def pressures(self, sim, tls: str) -> list[float]:
        out = []
        for phase in self.topo.lights[tls].by_phase:
            lanes: dict[str, list[float]] = {}
            for m, weight in phase:
                n, used = self.counts.approach(sim, m.in_lane)
                _, full = self.counts.exit(sim, m.out_lane)
                open_exit = not self.counts.exit_blocked(sim, m.out_lane, self.p.jam)
                value = weight * n * max(used - full, 0.05) if open_exit else 0.0
                lanes.setdefault(m.in_lane, []).append(value)
            # unknown turning shares: a lane counts with the mean of its movements
            out.append(sum(sum(v) / len(v) for v in lanes.values()))
        return out

    def act(self, sim) -> dict[str, int | None]:
        if int(sim.time_s) % self.p.decision_s:
            return {}
        req: dict[str, int | None] = {}
        for tls in self.tls_ids:
            m = sim.machines[tls]
            if m.n_phases < 2 or not m.min_green_satisfied:
                continue
            starving = [k for k in range(m.n_phases)
                        if k != m.phase and m.time_since_served[k] > self.p.max_red_s]  # fmt: skip
            if starving:
                req[tls] = max(starving, key=lambda k: m.time_since_served[k])
                continue
            pr = self.pressures(sim, tls)
            if self.p.cyclic:
                best = (m.phase + 1) % m.n_phases
            else:
                best = max(range(m.n_phases), key=lambda k: pr[k])
            better = pr[best] > pr[m.phase] * (1 + self.p.hysteresis)
            req[tls] = best if best != m.phase and better else None
        return req
