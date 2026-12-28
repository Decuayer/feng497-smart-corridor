"""Signal checks on a built SUMO network (sumolib, no simulation).

For every traffic light and every green state of its program:

* ``gg_conflicts``: foe link pairs that both show priority green 'G';
* ``unyielded``: foe link pairs that are both green where at least one is
  permissive 'g', but the junction's right-of-way matrix does not make a 'g'
  link yield to the other one (it must, or both would drive as if they had
  priority);
* ``unserved_lanes``: incoming lanes that never get green;
* ``timing``: the program's timing issues (see tls_plans.plan_issues).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import sumolib

from corridor_ai.common.config import SignalLimits
from corridor_ai.netbuild.tls_plans import plan_issues
from corridor_ai.sim.tls_model import GREEN_CHARS, is_green_state


@dataclass
class TLSCheck:
    tls_id: str
    n_links: int
    n_greens: int
    nodes: tuple[str, ...]
    gg_conflicts: list[tuple[str, int, int]] = field(default_factory=list)
    unyielded: list[tuple[str, int, int]] = field(default_factory=list)
    unserved_lanes: list[str] = field(default_factory=list)
    timing: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.gg_conflicts or self.unyielded or self.unserved_lanes or self.timing)


def link_connections(tls) -> dict[int, list[tuple[object, object]]]:
    """TLS link index -> [(node, connection)]."""
    out: dict[int, list] = {}
    for in_lane, out_lane, idx in tls.getConnections():
        node = in_lane.getEdge().getToNode()
        for conn in in_lane.getOutgoing():
            if conn.getToLane() == out_lane and conn.getTLLinkIndex() == idx:
                out.setdefault(idx, []).append((node, conn))
    return out


def check_tls(tls, limits: SignalLimits) -> TLSCheck:
    programs = tls.getPrograms()
    program = programs["0"] if "0" in programs else next(iter(programs.values()))
    phases = [(p.state, int(round(p.duration))) for p in program.getPhases()]
    links = link_connections(tls)
    n_links = len(phases[0][0])
    greens = [s for s, _ in phases if is_green_state(s)]
    res = TLSCheck(
        tls.getID(),
        n_links,
        len(set(greens)),
        tuple(sorted({n.getID() for v in links.values() for n, _ in v})),
    )
    res.timing = plan_issues(phases, limits)
    pairs = foe_pairs(tls, links, n_links)
    for s in dict.fromkeys(greens):
        for kind, i, j in _state_conflicts(s, pairs):
            (res.gg_conflicts if kind == "GG" else res.unyielded).append((s, i, j))
    lanes = {in_lane.getID(): idx for in_lane, _, idx in tls.getConnections()}
    served = {
        in_lane.getID()
        for in_lane, _, idx in tls.getConnections()
        if any(s[idx] in GREEN_CHARS for s in greens)
    }
    res.unserved_lanes = sorted(set(lanes) - served)
    return res


def foe_pairs(tls, links=None, n_links=None) -> list[tuple[int, int, object, object, object]]:
    """(i, j, node, conn_i, conn_j) for every pair of TLS links that are foes."""
    links = links if links is not None else link_connections(tls)
    n_links = n_links if n_links is not None else max(links) + 1
    pairs = []
    for i in range(n_links):
        for j in range(i + 1, n_links):
            for ni, ci in links.get(i, []):
                for nj, cj in links.get(j, []):
                    if ni is not nj:
                        continue
                    li, lj = ni.getLinkIndex(ci), ni.getLinkIndex(cj)
                    if li < 0 or lj < 0:
                        continue
                    try:
                        foe = ni.areFoes(li, lj) or ni.areFoes(lj, li)
                    except (KeyError, IndexError):
                        foe = False
                    if foe:
                        pairs.append((i, j, ni, ci, cj))
    return pairs


def _state_conflicts(s: str, pairs) -> list[tuple[str, int, int]]:
    out = []
    for i, j, node, ci, cj in pairs:
        a, b = s[i], s[j]
        if a not in GREEN_CHARS or b not in GREEN_CHARS:
            continue
        if a == "G" and b == "G":
            out.append(("GG", i, j))
            continue
        # a permissive 'g' link must yield to its foe
        if not ((a == "g" and node.forbids(cj, ci)) or (b == "g" and node.forbids(ci, cj))):
            out.append(("unyielded", i, j))
    return out


def resolve_conflicts(tls, states: list[str]) -> tuple[list[str], list[str]]:
    """Make every green state free of G/G and unyielded foe pairs.

    For a conflicting pair, the link that the junction's right-of-way matrix makes
    yield becomes permissive 'g'. If neither yields, the link with the higher index
    turns red in this state, provided another state still gives it green."""
    pairs = foe_pairs(tls)
    out, notes = [], []
    for s in states:
        cur = list(s)
        for _ in range(4 * len(pairs) + 1):
            bad = _state_conflicts("".join(cur), pairs)
            if not bad:
                break
            _, i, j = bad[0]
            node, ci, cj = next((n, a, b) for x, y, n, a, b in pairs if (x, y) == (i, j))
            if node.forbids(cj, ci) and cur[i] == "G":
                cur[i] = "g"
                notes.append(f"{s}: link {i} G->g (yields to {j})")
            elif node.forbids(ci, cj) and cur[j] == "G":
                cur[j] = "g"
                notes.append(f"{s}: link {j} G->g (yields to {i})")
            else:
                k = j if any(t[j] in GREEN_CHARS for t in states if t != s) else i
                if not any(t[k] in GREEN_CHARS for t in states if t != s):
                    raise RuntimeError(f"{tls.getID()}: cannot resolve conflict {i}/{j} in {s}")
                cur[k] = "r"
                notes.append(f"{s}: link {k} -> r (conflicts with {i if k == j else j}, no yield)")
        else:
            raise RuntimeError(f"{tls.getID()}: conflicts not resolved in {s}")
        out.append("".join(cur))
    return out, notes


def check_net(net_file: str, limits: SignalLimits | None = None) -> dict[str, TLSCheck]:
    limits = limits or SignalLimits()
    net = sumolib.net.readNet(str(net_file), withPrograms=True, withFoes=True)
    return {t.getID(): check_tls(t, limits) for t in net.getTrafficLights()}
