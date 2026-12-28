"""S4: spillback guard ("don't block the box"), a wrapper for any controller.

It looks at the requests on their way to the PhaseMachine. A phase is *blocked* when most of the
waiting vehicles it would serve want to enter full exits. The guard

* leaves a blocked phase after the minimum green, for the phase that can serve most vehicles;
* does not start a blocked phase while another phase can move vehicles.

It works on whole phases: switching single links off inside a green would need its own yellow
and all-red and would bypass the PhaseMachine. All signal limits therefore stay untouched.
"""

from __future__ import annotations

from dataclasses import dataclass

from corridor_ai.control.topology import LaneCounts, Topology


@dataclass(frozen=True)
class GuardParams:
    jam: float = 0.85  # share of exit storage taken by standing vehicles
    blocked_share: float = 0.5  # of the waiting vehicles of a phase
    min_vehicles: int = 2  # a phase is an alternative only with this many servable vehicles


class SpillbackGuard:
    def __init__(self, inner, topology: Topology, tls_ids, params: GuardParams) -> None:
        self.inner, self.topo, self.p = inner, topology, params
        self.guarded = tuple(tls_ids)
        self.tls_ids = tuple(inner.tls_ids)
        self.counts = LaneCounts(topology)
        self.interventions = 0

    def reset(self, sim) -> None:
        self.inner.reset(sim)
        self.counts, self.interventions = LaneCounts(self.topo), 0

    def demand(self, sim, tls: str, phase: int) -> tuple[float, float]:
        """(servable, blocked) vehicles of a phase; a lane's vehicles split over its exits."""
        lanes: dict[str, list[bool]] = {}
        for m, _ in self.topo.lights[tls].by_phase[phase]:
            lanes.setdefault(m.in_lane, []).append(
                self.counts.exit_blocked(sim, m.out_lane, self.p.jam)
            )
        free = stuck = 0.0
        for ln, flags in lanes.items():
            n = self.counts.approach(sim, ln)[0]
            share = sum(flags) / len(flags)
            free += n * (1 - share)
            stuck += n * share
        return free, stuck

    def _is_blocked(self, d: tuple[float, float]) -> bool:
        free, stuck = d
        return stuck > 0 and stuck >= self.p.blocked_share * (free + stuck)

    def act(self, sim) -> dict[str, int | None]:
        req = dict(self.inner.act(sim))
        for tls in self.guarded:
            m = sim.machines[tls]
            if m.n_phases < 2 or not m.min_green_satisfied:
                continue
            target = req.get(tls)
            ask = m.phase if target is None else target
            d = self.demand(sim, tls, ask)
            if not self._is_blocked(d):
                continue
            options = {k: self.demand(sim, tls, k) for k in range(m.n_phases) if k != ask}
            ok = {k: f for k, (f, s) in options.items()
                  if f >= self.p.min_vehicles and not self._is_blocked((f, s))}  # fmt: skip
            if not ok:
                continue
            best = max(ok, key=lambda k: ok[k])
            req[tls] = None if best == m.phase else best
            self.interventions += 1
        return req
