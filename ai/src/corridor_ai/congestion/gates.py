"""Where S5 meters: the core area, the lights on its border and their inbound phases.

ASSUMPTION: the core is the convex hull of the six pilot intersections plus a margin. It is the area
the project controls and where the worst queues stand; the municipality may draw another one.
"""

from __future__ import annotations

from typing import Any


def hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Convex hull, counter-clockwise (monotone chain)."""
    pts = sorted(set(points))

    def half(seq):
        out: list[tuple[float, float]] = []
        for p in seq:
            while len(out) >= 2 and _cross(out[-2], out[-1], p) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]

    return half(pts) + half(pts[::-1]) if len(pts) > 2 else pts


def _cross(o, a, b) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def inside(p: tuple[float, float], poly: list[tuple[float, float]], margin: float = 0.0) -> bool:
    """Within `margin` metres of a counter-clockwise convex polygon."""
    for a, b in zip(poly, poly[1:] + poly[:1], strict=True):
        length = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        if length and _cross(a, b, p) / length < -margin:
            return False
    return True


def core_edges(net, pilots: list[str], margin_m: float = 100.0) -> list[str]:
    centre = []
    for t in pilots:
        nodes = {c[0].getEdge().getToNode() for c in net.getTLS(t).getConnections()}
        centre += [n.getCoord() for n in nodes]
    poly = hull(centre)
    return sorted(
        e.getID() for e in net.getEdges()
        if inside(e.getFromNode().getCoord(), poly, margin_m)
        and inside(e.getToNode().getCoord(), poly, margin_m)
    )  # fmt: skip


def gate_phases(topology, core: set[str]) -> dict[str, frozenset[int]]:
    """Lights with a phase whose green mostly feeds the core from outside, and another phase that
    can take the saved green. Lights that feed the core in every phase cannot meter."""
    edge = lambda lane: lane.rsplit("_", 1)[0]  # noqa: E731
    gates = {}
    for tls, light in topology.lights.items():
        inbound = set()
        for k, phase in enumerate(light.by_phase):
            feed = sum(w for m, w in phase if edge(m.in_lane) not in core
                       and edge(m.out_lane) in core)  # fmt: skip
            total = sum(w for _, w in phase)
            if total and feed / total > 0.5:
                inbound.add(k)
        if inbound and len(inbound) < len(light.by_phase):
            gates[tls] = frozenset(inbound)
    return gates


def critical_accumulation(points: list[tuple[float, float]], width: float) -> dict[str, Any]:
    """Accumulation with the highest mean outflow (bins with at least 3 points)."""
    bins: dict[int, list[float]] = {}
    for n, q in points:
        bins.setdefault(int(n // width), []).append(q)
    rows = [(k * width + width / 2, sum(v) / len(v)) for k, v in sorted(bins.items())
            if len(v) >= 3]  # fmt: skip
    if not rows:
        raise ValueError("too few points for an MFD")
    best = max(rows, key=lambda r: r[1])
    return {"n_critical": best[0], "outflow": best[1], "reached": best is not rows[-1]}
