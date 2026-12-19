"""B1: optimised fixed-time plans: one common cycle, Webster splits for the period, offsets.

Offsets: light pairs are linked in order of the flow between them (strongest first), each time
shifting one group so that the platoon of the upstream light meets green downstream (the idea of
SUMO's tlsCoordinator). A light needs the common cycle or half of it to stay in step.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from corridor_ai.common.config import SignalLimits


@dataclass(frozen=True)
class TimedPlan:
    greens_s: tuple[int, ...]
    offset_s: int = 0

    def cycle_s(self, limits: SignalLimits) -> int:
        return sum(self.greens_s) + len(self.greens_s) * (limits.yellow_s + limits.all_red_s)

    def start_of(self, phase: int, limits: SignalLimits) -> int:
        return sum(self.greens_s[:phase]) + phase * (limits.yellow_s + limits.all_red_s)


def splits_for_cycle(y: list[float], cycle_s: int, limits: SignalLimits) -> tuple[int, ...]:
    """Greens that fill the cycle in proportion to the flow ratios, within 10-60 s."""
    n = len(y)
    avail = cycle_s - n * (limits.yellow_s + limits.all_red_s)
    lo, hi = limits.min_green_s, limits.max_green_s
    if not n * lo <= avail <= n * hi:
        raise ValueError(f"cycle {cycle_s} s does not fit {n} phases")
    total = sum(y)
    share = [v / total for v in y] if total > 0 else [1 / n] * n
    g = [min(max(round(avail * s), lo), hi) for s in share]
    while sum(g) != avail:  # hand the rounding and clamping rest to the neediest/least needy
        up = sum(g) < avail
        idx = [i for i in range(n) if (g[i] < hi if up else g[i] > lo)]
        pick = (max if up else min)(idx, key=lambda i: share[i] * avail - g[i])
        g[pick] += 1 if up else -1
    return tuple(g)


@dataclass(frozen=True)
class Link:
    up: str
    up_phase: int
    down: str
    down_phase: int
    flow: float
    travel_s: float


def coordinate(
    plans: dict[str, TimedPlan], links: list[Link], limits: SignalLimits
) -> dict[str, TimedPlan]:
    """Offsets by merging groups of lights along the strongest flows first."""
    group = {t: t for t in plans}
    members = {t: [t] for t in plans}
    offset = {t: 0 for t in plans}
    for ln in sorted(links, key=lambda x: (-x.flow, x.up, x.down)):
        a, b = group.get(ln.up), group.get(ln.down)
        if a is None or b is None or a == b:
            continue
        leave = offset[ln.up] + plans[ln.up].start_of(ln.up_phase, limits)
        want = round(leave + ln.travel_s) - plans[ln.down].start_of(ln.down_phase, limits)
        shift = want - offset[ln.down]
        for t in members[b]:
            offset[t] += shift
            group[t] = a
        members[a] += members.pop(b)
    return {t: TimedPlan(p.greens_s, offset[t] % p.cycle_s(limits)) for t, p in plans.items()}


def platoon_links(net, routes: list[tuple[list[str], float]], models) -> list[Link]:
    """Flow between consecutive lights on the routes, with the phase that serves each end."""
    flow: dict[tuple, float] = defaultdict(float)
    travel: dict[tuple, float] = {}
    for edges, vph in routes:
        last = None
        t = 0.0
        for a, b in zip(edges, edges[1:], strict=False):
            ea = net.getEdge(a)
            if last is not None:
                t += ea.getLength() / ea.getSpeed()
            conns = [c for c in ea.getOutgoing().get(net.getEdge(b), []) if c.getTLSID()]
            if not conns:
                continue
            tls, i = conns[0].getTLSID(), conns[0].getTLLinkIndex()
            phase = next((k for k, s in enumerate(models[tls].green_states) if s[i] in "Gg"), None)
            if phase is None:
                last = None
                continue
            if last is not None and last[0] != tls:
                key = (*last, tls, phase)
                flow[key] += vph
                travel[key] = t
            last, t = (tls, phase), 0.0
    return [Link(*k, flow=v, travel_s=travel[k]) for k, v in flow.items()]


class TimedPlanController:
    """Follows the clock: the phase shown depends on (time - offset) within the cycle."""

    def __init__(self, plans: dict[str, TimedPlan]) -> None:
        self.plans = plans
        self.tls_ids = tuple(plans)

    def reset(self, sim) -> None:  # noqa: ARG002 - interface
        return None

    def target(self, tls: str, t: float, limits: SignalLimits) -> int:
        p = self.plans[tls]
        pos = (t - p.offset_s) % p.cycle_s(limits)
        for k in range(len(p.greens_s)):
            if pos < p.start_of(k, limits) + p.greens_s[k]:
                return k
        return 0

    def act(self, sim) -> dict[str, int | None]:
        out: dict[str, int | None] = {}
        for tls in self.plans:
            m = sim.machines[tls]
            if m.n_phases < 2 or m.in_transition:
                continue
            k = self.target(tls, sim.time_s, m.limits)
            out[tls] = None if k == m.phase else k
        return out
