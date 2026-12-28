"""S5: perimeter gating of the Alsancak core (MFD feedback), a wrapper for any controller.

A PI regulator (Keyvan-Ekbatani et al. 2012) holds the number of vehicles in the core near the
critical accumulation n*, where the network discharges most:

    u(k) = u(k-1) - Kp (n(k) - n(k-1)) / n* + Ki (n* - n(k)) / n*,   u in [u_min, 1]

`u` is the share of the maximum green that phases feeding the core may use at the gate lights;
the rest goes to the other phases. Gating is off (u = 1) until the core reaches `on_share` n*.
The queue waits outside the core; its delay counts in every KPI.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GateParams:
    n_critical: float
    kp: float = 1.5
    ki: float = 0.3
    period_s: int = 60
    u_min: float = 0.3
    on_share: float = 0.85


class PerimeterGate:
    """`gates`: light -> set of phases that let traffic into the core."""

    def __init__(self, inner, core_edges, gates: dict[str, frozenset[int]], params: GateParams):
        self.inner, self.core, self.gates, self.p = inner, tuple(core_edges), gates, params
        self.tls_ids = tuple(inner.tls_ids)
        self.u, self.prev = 1.0, None
        self.history: list[tuple[float, int, float]] = []

    def reset(self, sim) -> None:
        self.inner.reset(sim)
        self.u, self.prev, self.history = 1.0, None, []

    def accumulation(self, sim) -> int:
        return sum(int(sim.api.edge.getLastStepVehicleNumber(e)) for e in self.core)

    def regulate(self, n: int) -> float:
        p = self.p
        if self.prev is None or (self.u >= 1 and n < p.on_share * p.n_critical):
            self.u = 1.0
        else:
            step = -p.kp * (n - self.prev) + p.ki * (p.n_critical - n)
            self.u = min(max(self.u + step / p.n_critical, p.u_min), 1.0)
        self.prev = n
        return self.u

    def act(self, sim) -> dict[str, int | None]:
        if int(sim.time_s) % self.p.period_s == 0:
            n = self.accumulation(sim)
            self.history.append((sim.time_s, n, self.regulate(n)))
        req = dict(self.inner.act(sim))
        if self.u >= 1:
            return req
        for tls, inbound in self.gates.items():
            m = sim.machines[tls]
            if m.n_phases < 2 or not m.min_green_satisfied:
                continue
            lim = m.limits
            cap = lim.min_green_s + self.u * (lim.max_green_s - lim.min_green_s)
            others = [k for k in range(m.n_phases) if k not in inbound]
            if not others:
                continue
            if m.phase in inbound:
                if m.green_elapsed >= cap and req.get(tls) in (None, *inbound):
                    req[tls] = max(others, key=lambda k: m.time_since_served[k])
            elif req.get(tls) in inbound:
                # give the saved green to the other phases before the core is fed again
                if m.green_elapsed < lim.min_green_s + (1 - self.u) * (
                    lim.max_green_s - lim.min_green_s
                ):
                    req[tls] = None
        return req
