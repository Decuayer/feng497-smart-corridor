"""Network fixes of izmir_twin_v2, driven by `fixes` in the build configuration.

* `signals`: crossings that get a traffic light (list of OSM node ids with the reason);
* `zipper_merges`: arterial merges with more lanes in than out alternate (zipper) instead of
  starving the minor road behind a saturated main road;
* `merge_compatible_phases`: two green phases whose union adds no new conflicting pair are one
  phase, and a phase that serves only local-street links becomes a yielding green inside
  another phase. Such phases only cost the arterial green and lost time.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

ARTERIAL = ("trunk", "primary", "secondary", "tertiary")


def road_class(edge_type: str) -> str:
    return edge_type.removeprefix("highway.").removesuffix("_link")


def is_arterial(edge) -> bool:
    return road_class(edge.getType()) in ARTERIAL


def is_zipper_merge(node) -> bool:
    """Arterial merge: two or more roads into one, with more lanes in than out.

    A second exit is accepted at a merge with a diverge (two in, two out) when only one road feeds
    it and the paths do not cross: they would if the main road turned left into a two-way road."""
    inc, out = list(node.getIncoming()), list(node.getOutgoing())
    if len(inc) < 2 or not all(is_arterial(e) for e in inc + out):
        return False
    if len(out) == 1:
        return sum(e.getLaneNumber() for e in inc) > out[0].getLaneNumber()
    if len(inc) != 2 or len(out) != 2:
        return False
    into = {o.getID(): [e.getOutgoing().get(o, []) for e in inc] for o in out}
    shared = [o for o in out if all(into[o.getID()])]
    if len(shared) != 1:
        return False
    side = next(o for o in out if o is not shared[0])
    tails = {e.getFromNode().getID() for e in inc}
    if side.getToNode().getID() in tails and any(
        c.getDirection().lower() == "l" for cs in into[side.getID()] for c in cs
    ):
        return False
    lanes = sum(len({c.getFromLane().getIndex() for c in cs}) for cs in into[shared[0].getID()])
    return lanes > shared[0].getLaneNumber()


def node_patches(net, fixes: dict[str, Any], assigned: set[str], joins: list[set[str]]):
    """(node id, x, y, type) for every fixed node, and the signal ids that matched no node."""
    wanted = {str(s["node"]) for s in fixes.get("signals", [])}
    found: set[str] = set()
    out = []
    for n in sorted(net.getNodes(), key=lambda n: n.getID()):
        tokens = set(n.getID().split("_"))
        for j in joins:  # long joined ids are shortened by netconvert: use the join lists
            if j & tokens:
                tokens |= j
        hit = tokens & wanted
        found |= hit
        if n.getID() in assigned or n.getType() == "traffic_light":
            continue
        x, y = n.getCoord()
        if hit:
            out.append((n.getID(), x, y, "traffic_light"))
        elif fixes.get("zipper_merges") and is_zipper_merge(n):
            out.append((n.getID(), x, y, "zipper"))
    return out, sorted(wanted - found)


def append_nodes(path: Path, patches) -> None:
    rows = [f'    <node id="{i}" x="{x:.2f}" y="{y:.2f}" type="{t}"/>' for i, x, y, t in patches]
    text = path.read_text("utf-8")
    path.write_text(text.replace("</nodes>", "\n".join(rows) + "\n</nodes>"), "utf-8")


def merge_states(states: list[str], foes: set[tuple[int, int]], valid) -> list[str]:
    """Merge green states while the union creates no foe pair that neither state had.

    `foes` holds link pairs (i < j); `valid(state)` is the full conflict check."""

    def both_green(s: str) -> set[tuple[int, int]]:
        return {(i, j) for i, j in foes if s[i] in "Gg" and s[j] in "Gg"}

    rank = {"G": 2, "g": 1}
    cur = list(states)
    merged = True
    while merged and len(cur) > 2:
        merged = False
        for a in range(len(cur)):
            for b in range(a + 1, len(cur)):
                u = "".join(max(x, y, key=lambda c: rank.get(c, 0)) for x, y in zip(
                    cur[a], cur[b], strict=True))  # fmt: skip
                if both_green(u) <= both_green(cur[a]) | both_green(cur[b]) and valid(u):
                    cur[a] = u
                    del cur[b]
                    merged = True
                    break
            if merged:
                break
    return cur


def fold_local_phases(states: list[str], local: set[int], valid) -> list[str]:
    """Drop phases that exist only for local-street links: those links get a yielding green `g`
    inside another phase, if the conflict check accepts it there (they must yield)."""
    cur = list(states)
    k = 0
    while k < len(cur) and len(cur) > 2:
        others = cur[:k] + cur[k + 1 :]
        own = [i for i, c in enumerate(cur[k])
               if c in "Gg" and not any(o[i] in "Gg" for o in others)]  # fmt: skip
        if own and set(own) <= local:
            for m, o in enumerate(others):
                u = "".join("g" if i in own else c for i, c in enumerate(o))
                if valid(u):
                    others[m] = u
                    cur = others
                    break
            else:
                k += 1
            continue
        k += 1
    return cur


def merge_programs(net_file: Path, tll: Path) -> dict[str, tuple[int, int]]:
    """Rewrite `tll` with compatible phases merged; returns light -> (phases before, after)."""
    import sumolib
    from corridor_ai.common.config import SignalLimits
    from corridor_ai.netbuild.checks import _state_conflicts, foe_pairs
    from corridor_ai.netbuild.tls_plans import build_plan

    from corridor_twin.plans import is_green, read_programs

    limits = SignalLimits()
    net = sumolib.net.readNet(str(net_file), withPrograms=True, withFoes=True)
    changed: dict[str, tuple[int, int]] = {}
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<tlLogics>"]
    for tid, phases in sorted(read_programs(tll).items()):
        greens = [s for s, _ in phases if is_green(s)]
        if len(greens) > 2:
            pairs = foe_pairs(net.getTLS(tid))

            def valid(s: str, pairs=pairs) -> bool:
                return not _state_conflicts(s, pairs)

            links: dict[int, bool] = {}
            for lane, _, i in net.getTLS(tid).getConnections():
                links[i] = links.get(i, True) and not is_arterial(lane.getEdge())
            new = merge_states(greens, {(p[0], p[1]) for p in pairs}, valid)
            new = fold_local_phases(new, {i for i, loc in links.items() if loc}, valid)
            if len(new) < len(greens):
                changed[tid] = (len(greens), len(new))
                plan = build_plan([(s, 30) for s in new], limits, 0, None, source="merged")
                phases = plan.phases(limits)
        lines.append(f'    <tlLogic id="{tid}" type="static" programID="0" offset="0">')
        lines += [f'        <phase duration="{d}" state="{s}"/>' for s, d in phases]
        lines.append("    </tlLogic>")
    tll.write_text("\n".join(lines + ["</tlLogics>"]) + "\n", "utf-8")
    return changed
