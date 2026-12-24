"""S1: capacity-aware max-pressure control with finite storage.

Weight of a movement = vehicles on its approach x the share of the exit's storage that is still
free (capacity-aware back-pressure, after Gregoire et al. 2014). A movement into a full exit has no
weight: finite storage is what the original algorithm ignores. Every switch costs 4 s of yellow
and all-red, so a green with vehicles on it is held for `hold_s` before a switch is considered.
(A first version used the difference of the storage shares; it starved Basmane, whose exits are
busy all the time, and was 20 % worse than fixed-time on the calibration seeds.)

* acyclic: after the minimum green, switch to the phase with the most pressure, if it beats the
  current one by `hysteresis` (a switch costs 4 s of yellow and all-red);
* cyclic: keep the program order; leave the phase as soon as the next one has more pressure.

A phase that waited longer than `max_red_s` is served next in both variants.

`s1_fair` adds, all off by default:

* `wait_s`: standing time counts as pressure, one more vehicle per `wait_s` seconds that a vehicle
  has stood on the approach. A side street with three cars that wait two minutes can then beat a
  full arterial, long before `max_red_s`.
* `plan_bias`: the phase that the coordinated plan (B1) shows now gets this much more pressure, so
  the lights of an arterial stay in step unless the queues say otherwise.
* `plan_lights`: lights that follow the plan and nothing else.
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
    hold_s: int = 20
    wait_s: float = 0.0  # 0 = off
    plan_bias: float = 0.0
    plan_lights: tuple[str, ...] = ()


class MaxPressure:
    def __init__(
        self, models, topology: Topology, tls_ids, params: MaxPressureParams, plan=None
    ) -> None:
        """`plan`: a TimedPlanController for `plan_bias` and `plan_lights`."""
        if plan is None and (params.plan_bias or params.plan_lights):
            raise ValueError("plan_bias and plan_lights need the B1 plans")
        self.models, self.topo, self.p, self.plan = models, topology, params, plan
        self.tls_ids = tuple(tls_ids)
        self.counts = LaneCounts(topology)

    def reset(self, sim) -> None:  # noqa: ARG002 - interface
        self.counts = LaneCounts(self.topo)

    def pressures(self, sim, tls: str) -> list[float]:
        out = []
        for phase in self.topo.lights[tls].by_phase:
            lanes: dict[str, list[float]] = {}
            for m, weight in phase:
                n, _ = self.counts.approach(sim, m.in_lane)
                if self.p.wait_s:
                    n += self.counts.standing_s(sim, m.in_lane) / self.p.wait_s
                _, full = self.counts.exit(sim, m.out_lane)
                open_exit = not self.counts.exit_blocked(sim, m.out_lane, self.p.jam)
                value = weight * n * (1 - full * full) if open_exit else 0.0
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
            planned = None
            if self.plan is not None and tls in self.plan.plans:
                planned = self.plan.target(tls, sim.time_s, m.limits)
            if tls in self.p.plan_lights and planned is not None:
                req[tls] = None if planned == m.phase else planned
                continue
            starving = [k for k in range(m.n_phases)
                        if k != m.phase and m.time_since_served[k] > self.p.max_red_s]  # fmt: skip
            if starving:
                req[tls] = max(starving, key=lambda k: m.time_since_served[k])
                continue
            pr = self.pressures(sim, tls)
            if planned is not None:
                pr[planned] *= 1 + self.p.plan_bias
            if m.green_elapsed < self.p.hold_s and pr[m.phase] > 0:
                continue
            if self.p.cyclic:
                best = (m.phase + 1) % m.n_phases
            else:
                best = max(range(m.n_phases), key=lambda k: pr[k])
            better = pr[best] > pr[m.phase] * (1 + self.p.hysteresis)
            req[tls] = best if best != m.phase and better else None
        return req
