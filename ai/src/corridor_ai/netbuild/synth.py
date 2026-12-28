"""Phase synthesis by approach groups (sumolib, no simulation).

netconvert's generated plans can split a large joined junction into many short
phases (e.g. 7 x 10 s), which starves every approach. This builds a plan with as
few green phases as the junction geometry allows:

* a movement group is every link of one incoming approach (lane-consistent: a
  lane never shows green and red at the same time);
* two links may be green together only if they are not foes, or if their
  conflict is permissive: a merge into the same outgoing edge, or a left turn
  yielding to opposing traffic (approach headings differ by more than
  ``OPPOSING_DEG``), and the junction's right-of-way matrix makes that link
  yield (it is then shown as permissive 'g', see checks.resolve_conflicts).
  Crossing movements are never green together;
* phases: a greedy cover of the groups, most-constrained group first, each phase
  extended with every other group that is compatible with all of its members.
"""

from __future__ import annotations

import math

from corridor_ai.netbuild.checks import foe_pairs, link_connections

OPPOSING_DEG = 120.0
LEFT = {"l", "L", "t"}


def _heading(edge) -> float:
    shape = edge.getShape()
    (x0, y0), (x1, y1) = shape[-2], shape[-1]
    return math.degrees(math.atan2(y1 - y0, x1 - x0))


def _permissive(node, ci, cj) -> bool:
    """Link i may be green together with foe j if i yields (merge or opposed left)."""
    if not node.forbids(cj, ci):
        return False
    if ci.getTo() == cj.getTo():
        return True  # merge into the same outgoing edge
    if ci.getDirection() in LEFT:
        diff = abs((_heading(ci.getFrom()) - _heading(cj.getFrom()) + 180) % 360 - 180)
        return diff > OPPOSING_DEG
    return False


def synthesize(tls) -> list[str]:
    links = link_connections(tls)
    n = max(links) + 1
    hard: set[tuple[int, int]] = set()
    for i, j, node, ci, cj in foe_pairs(tls, links, n):
        if not (_permissive(node, ci, cj) or _permissive(node, cj, ci)):
            hard.add((i, j))
            hard.add((j, i))
    groups: dict[str, list[int]] = {}
    for idx in range(n):
        if idx in links:
            groups.setdefault(links[idx][0][1].getFrom().getID(), []).append(idx)
    keys = sorted(groups)

    def compatible(a: str, b: str) -> bool:
        return not any((i, j) in hard for i in groups[a] for j in groups[b])

    # a group whose own links conflict cannot be served lane-consistently: split by link
    for k in list(keys):
        if any((i, j) in hard for i in groups[k] for j in groups[k]):
            for idx in groups.pop(k):
                groups[f"{k}#{idx}"] = [idx]
    keys = sorted(groups)
    degree = {k: sum(not compatible(k, o) for o in keys if o != k) for k in keys}
    order = sorted(keys, key=lambda k: (-degree[k], k))
    phases: list[list[str]] = []
    covered: set[str] = set()
    for k in order:
        if k in covered:
            continue
        ph = [k]
        for o in sorted(order, key=lambda o: (o in covered, -degree[o], o)):
            if o not in ph and all(compatible(o, m) for m in ph):
                ph.append(o)
        phases.append(ph)
        covered.update(ph)
    states = []
    for ph in phases:
        green = {i for k in ph for i in groups[k]}
        states.append("".join("G" if i in green else "r" for i in range(n)))
    return states
