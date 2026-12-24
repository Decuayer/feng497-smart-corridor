"""Capacity-aware O/D of izmir_twin_v2: a linear programme over arterial cordon routes.

izmir_twin_v1 sampled random routes until the counts matched. That met the Fevzi Paşa count by
sending most of it through one-lane alleys. Here:

* candidate routes run on arterials only, from one cordon edge to another;
* the programme first matches the counts, then fills the assumed entry loads, and never asks a
  lane, a green share or a turn for more than `capacity_use` of its capacity;
* a count is a target *and* an upper limit, so a count can reduce demand (needed for the camera
  scenarios: the v1 twin carried 980 veh/h where the camera counted 344).

ASSUMPTION: no O/D survey exists, so the split between routes is one feasible solution, not an
observation. `max_route_share` keeps it from putting a whole entry on a single route.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from corridor_twin.fixes import is_arterial

GREEN = "Gg"


@dataclass
class ODResult:
    routes: list[tuple[str, ...]]
    flows: list[float]  # veh/h per route
    counts: dict[str, float]  # count edge -> veh/h in the solution
    wanted_counts: dict[str, float]  # count edge -> target veh/h
    entries: dict[str, tuple[float, float]]  # entry edge -> (wanted, unmet) veh/h
    binding: list[tuple[float, str]] = field(default_factory=list)  # (use of capacity, edge)
    # (shadow price, edge or turn): what one more veh/h of capacity there is worth
    prices: list[tuple[float, str]] = field(default_factory=list)

    @property
    def total(self) -> float:
        return sum(self.flows)


def link_green_shares(net) -> dict[tuple[str, int], float]:
    """(light, link) -> share of the cycle with green; a yielding green counts half."""
    out: dict[tuple[str, int], float] = {}
    for t in net.getTrafficLights():
        phases = next(iter(t.getPrograms().values())).getPhases()
        cycle = sum(p.duration for p in phases)
        for i in {c[2] for c in t.getConnections()}:
            out[t.getID(), i] = (
                sum(p.duration * (1.0 if p.state[i] == "G" else 0.5)
                    for p in phases if p.state[i] in GREEN) / cycle
            )  # fmt: skip
    return out


def lane_green_shares(net) -> dict[str, float]:
    """Lane -> largest green share of its links (1.0 for lanes without a light)."""
    out: dict[str, float] = {}
    for t in net.getTrafficLights():
        phases = next(iter(t.getPrograms().values())).getPhases()
        cycle = sum(p.duration for p in phases)
        for lane, _, i in t.getConnections():
            g = sum(p.duration for p in phases if p.state[i] in GREEN) / cycle
            out[lane.getID()] = max(out.get(lane.getID(), 0.0), g)
    return out


def candidate_routes(
    net, k: int = 6, penalty: float = 0.5, strict: bool = False
) -> tuple[list[tuple[str, ...]], list]:
    """Loop-free arterial routes between cordon edges: k rounds of shortest paths, each round
    making the edges already used more expensive (so alternatives appear).
    `strict`: only roads that really end at the map edge (`demand.cordon`; twins from v3 on)."""
    import networkx as nx

    from corridor_twin.demand import _boundary, cordon

    at_edge = cordon if strict else _boundary

    art = [e for e in net.getEdges() if is_arterial(e) and e.allows("passenger")]
    ids = {e.getID() for e in art}
    g = nx.DiGraph()
    for e in art:
        for o in e.getOutgoing():
            if o.getID() in ids:
                g.add_edge(e.getID(), o.getID(), w=o.getLength() / o.getSpeed() + 2)
    entries = sorted(e.getID() for e in art if at_edge(e.getFromNode()) and e.getID() in g)
    exits = sorted(e.getID() for e in art if at_edge(e.getToNode()))
    routes: set[tuple[str, ...]] = set()
    for s in entries:
        use: dict[str, int] = defaultdict(int)
        for _ in range(k):
            _, paths = nx.single_source_dijkstra(
                g, s, weight=lambda a, b, d, use=use: d["w"] * (1 + penalty * use[b])
            )
            new = {tuple(paths[x]) for x in exits if x in paths and x != s and len(paths[x]) > 2}
            routes |= new
            for b in {b for r in new for b in r[1:]}:
                use[b] += 1

    def loop_free(r: tuple[str, ...]) -> bool:
        nodes = [net.getEdge(e).getToNode().getID() for e in r]
        return len(set(nodes)) == len(nodes)

    return sorted(r for r in routes if loop_free(r)), entries


def routes_via(net, edge: str, entries: list[str], k: int = 6) -> list[tuple[str, ...]]:
    """Routes through one street that the arterial set leaves out (e.g. a slip road into a local
    street that a camera counts): the k nearest entries, then on to the nearest way out."""
    from corridor_twin.demand import _boundary

    via = net.getEdge(edge)
    heads = []
    for e in entries:
        path, cost = net.getFastestPath(net.getEdge(e), via, vClass="passenger")
        if path:
            heads.append((cost, [x.getID() for x in path]))
    tails = []
    for e in net.getEdges():
        if _boundary(e.getToNode()) and e.allows("passenger"):
            path, cost = net.getFastestPath(via, e, vClass="passenger")
            if path:
                tails.append((cost, [x.getID() for x in path]))
    if not heads or not tails:
        raise ValueError(f"no way in or out for edge {edge}")
    tail = min(tails)[1]
    return [tuple(h + tail[1:]) for _, h in sorted(heads)[:k]
            if len({*h, *tail}) == len(h) + len(tail) - 1]  # fmt: skip


def turn_capacities(net, moves, saturation: float) -> list[float]:
    links = link_green_shares(net)
    out = []
    for a, b in moves:
        ea, eb = net.getEdge(a), net.getEdge(b)
        zipper = ea.getToNode().getType() == "zipper"
        lanes: dict[int, float] = defaultdict(float)
        for c in ea.getOutgoing()[eb]:
            i = c.getFromLane().getIndex()
            if c.getTLSID():
                share = links[c.getTLSID(), c.getTLLinkIndex()]
            else:  # minor links at priority junctions: half
                share = 1.0 if zipper or c.getState() in "M=" else 0.5
            lanes[i] = max(lanes[i], share)
        out.append(saturation * min(sum(lanes.values()), eb.getLaneNumber()))
    return out


def green_variables(net, edges, moves, saturation: float, cycle_s: float = 120.0):
    """Capacity without a given plan: cap = const + coef @ share, share = one green share per phase.

    Returns const, coef, the lower and upper bounds of the shares and, per light, the columns whose
    sum may not exceed 1 - lost time. Limits: 10-60 s green, 4 s yellow and all-red per phase."""
    import numpy as np
    import scipy.sparse as sp

    cols: dict[tuple[str, int], int] = {}
    low, high, groups, state = [], [], [], {}
    for t in net.getTrafficLights():
        phases = [p.state for p in next(iter(t.getPrograms().values())).getPhases()
                  if any(c in GREEN for c in p.state) and "y" not in p.state]  # fmt: skip
        n = len(phases)
        for k, st in enumerate(phases):
            cols[t.getID(), k] = len(low)
            state[t.getID(), k] = st
            low.append(10 / cycle_s)
            high.append(60 / (60 + 10 * (n - 1) + 4 * n))
        groups.append(([cols[t.getID(), k] for k in range(n)], 1 - 4 * n / cycle_s))
    links_of: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for t in net.getTrafficLights():
        for lane, _, i in t.getConnections():
            links_of[lane.getID()].append((t.getID(), i))
    const = np.zeros(len(edges) + len(moves))
    coef = sp.lil_matrix((len(const), len(low)))
    for r, e in enumerate(edges):
        for ln in net.getEdge(e).getLanes():
            if not ln.allows("passenger"):
                continue
            links = links_of.get(ln.getID())
            if not links:
                const[r] += saturation
                continue
            for (t, k), c in cols.items():
                if any(t == tt and state[t, k][i] in GREEN for tt, i in links):
                    coef[r, c] += saturation
    for q, (a, b) in enumerate(moves):
        r = len(edges) + q
        ea, eb = net.getEdge(a), net.getEdge(b)
        zipper = ea.getToNode().getType() == "zipper"
        lanes: dict[int, float] = {}
        for c in ea.getOutgoing()[eb]:
            i = c.getFromLane().getIndex()
            if not c.getTLSID():
                lanes[i] = max(lanes.get(i, 0.0), 1.0 if zipper or c.getState() in "M=" else 0.5)
            elif i not in lanes:
                lanes[i] = 0.0
                for (t, k), col in cols.items():
                    if t == c.getTLSID() and (s := state[t, k][c.getTLLinkIndex()]) in GREEN:
                        coef[r, col] += saturation * (1.0 if s == "G" else 0.5)
        const[r] = saturation * min(sum(lanes.values()), eb.getLaneNumber())
    return const, coef.tocsr(), np.array(low), np.array(high), groups


def pair_limits(
    routes: list[tuple[str, ...]], wanted: dict[str, float], exits: dict[str, float], slack: float
) -> dict[tuple[str, str], float]:
    """Upper limit (veh/h) per entry-exit pair: `slack` x the entry's load x the exit's share of the
    capacity of all exits this entry reaches."""
    pairs = sorted({(r[0], r[-1]) for r in routes})
    total: dict[str, float] = defaultdict(float)
    for a, b in pairs:
        total[a] += exits.get(b, 0.0)
    return {
        (a, b): slack * wanted.get(a, 0.0) * exits.get(b, 0.0) / total[a]
        for a, b in pairs
        if total[a] > 0
    }


def solve(
    net,
    routes: list[tuple[str, ...]],
    wanted: dict[str, float],
    counts: dict[str, float],
    saturation: float = 1800.0,
    capacity_use: float = 0.95,
    max_route_share: float = 0.35,
    physical: dict[str, float] | None = None,
    delay_steps: list[list[float]] | None = None,
    free_green: bool = False,
    exits: dict[str, float] | None = None,
    exit_slack: float = 1.5,
) -> ODResult:
    """Route flows (veh/h). Priorities: counts (cost 100 per missing vehicle), entry loads (1),
    then short travel times.

    `wanted` is an assumption (entry load), the counts are observed. With `physical` (what an entry
    can carry) an entry may exceed its assumed load, at cost 5, when a count needs the vehicles.
    Without it the assumed load caps the counts too (v2).

    `delay_steps`: [share of capacity, extra seconds per vehicle above it], a stepwise volume-delay
    curve for streets and turns. Without it the shortest route is filled to its limit (v2).

    `free_green`: the green shares are variables within the signal limits, not those of the plans in
    `net`. The demand then fits some feasible plan instead of today's plan (sensitivity test).

    `exits` (exit -> capacity): spread the destinations with `pair_limits`. For areas without
    counts: nothing else keeps an entry from using its nearest exits only, past the pilot lights.
    Pairs with a route through a count are not limited."""
    import numpy as np
    import scipy.sparse as sp
    from scipy.optimize import linprog

    n = len(routes)
    edges = sorted({e for r in routes for e in r})
    ix = {e: i for i, e in enumerate(edges)}
    missing = [e for e in counts if e not in ix]
    if missing:
        raise ValueError(f"no candidate route passes the count edges {missing}")
    moves = sorted({(a, b) for r in routes for a, b in zip(r, r[1:], strict=False)})
    mx = {m: i for i, m in enumerate(moves)}
    on_edge = sp.lil_matrix((len(edges), n))
    on_move = sp.lil_matrix((len(moves), n))
    for j, r in enumerate(routes):
        for e in r:
            on_edge[ix[e], j] = 1
        for m in zip(r, r[1:], strict=False):
            on_move[mx[m], j] = 1
    on_edge = on_edge.tocsr()
    green = lane_green_shares(net)
    cap_e = np.array([
        sum(saturation * green.get(ln.getID(), 1.0)
            for ln in net.getEdge(e).getLanes() if ln.allows("passenger"))
        for e in edges
    ])  # fmt: skip
    cap_m = np.array(turn_capacities(net, moves, saturation))
    names = sorted(wanted)
    m, k = len(counts), len(names)
    x = k if physical else 0
    size = n + m + k + x  # route flows, missing counts, missing entry flow, flow above the load
    time = np.array([
        sum(net.getEdge(e).getLength() / net.getEdge(e).getSpeed() for e in r) for r in routes
    ])  # fmt: skip
    cost = np.concatenate([time * 1e-4, np.full(m, 100.0), np.full(k, 1.0), np.full(x, 5.0)])
    eq = sp.lil_matrix((m + k, size))
    rhs = []
    for i, (e, v) in enumerate(counts.items()):
        eq[i, :n] = on_edge[ix[e]]
        eq[i, n + i] = 1
        rhs.append(v)
    by_entry: dict[str, list[int]] = defaultdict(list)
    for j, r in enumerate(routes):
        by_entry[r[0]].append(j)
    upper = np.full(size, np.inf)
    for i, e in enumerate(names):
        for j in by_entry.get(e, []):
            eq[m + i, j] = 1
            upper[j] = max((physical or wanted)[e] * max_route_share, 20.0)
        eq[m + i, n + m + i] = 1
        if physical:
            eq[m + i, n + m + k + i] = -1
            upper[n + m + k + i] = max(physical[e] - wanted[e], 0.0)
        rhs.append(wanted[e])
    limits = sp.vstack([on_edge, on_move.tocsr()])
    cap = np.concatenate([cap_e, cap_m])
    rows = [[limits, sp.csr_matrix((len(cap), size - n))]]
    b_ub = [capacity_use * cap]
    if free_green:
        const, coef, g_low, g_high, groups = green_variables(net, edges, moves, saturation)
        b_ub = [capacity_use * const]
    for share, extra_s in delay_steps or []:  # flow - over <= share x capacity
        rows = [[*r, sp.csr_matrix((r[0].shape[0], len(cap)))] for r in rows]
        blank = [sp.csr_matrix((len(cap), b.shape[1])) for b in rows[0][1:-1]]
        rows.append([limits, *blank, -sp.identity(len(cap))])
        b_ub.append(share * (const if free_green else cap))
        cost = np.concatenate([cost, np.full(len(cap), extra_s * 1e-4)])
        upper = np.concatenate([upper, np.full(len(cap), np.inf)])
    a_ub, low = sp.vstack([sp.hstack(r) for r in rows]).tocsr(), np.zeros(len(cost))
    if free_green:
        use_of = [capacity_use, *(s for s, _ in delay_steps or [])]
        a_ub = sp.hstack([a_ub, sp.vstack([-u * coef for u in use_of])])
        lost = sp.lil_matrix((len(groups), a_ub.shape[1]))
        for i, (members, _) in enumerate(groups):
            for c in members:
                lost[i, len(cost) + c] = 1
        a_ub = sp.vstack([a_ub, lost]).tocsr()
        b_ub.append(np.array([limit for _, limit in groups]))
        cost = np.concatenate([cost, np.zeros(len(g_low))])
        low, upper = np.concatenate([low, g_low]), np.concatenate([upper, g_high])
    if exits:
        limit = pair_limits(routes, wanted, exits, exit_slack)
        for r in routes:  # a count is observed: it decides about its routes, not this assumption
            if any(e in counts for e in r):
                limit.pop((r[0], r[-1]), None)
        px = {p: i for i, p in enumerate(limit)}
        spread = sp.lil_matrix((len(limit), a_ub.shape[1]))
        for j, r in enumerate(routes):
            if (r[0], r[-1]) in px:
                spread[px[r[0], r[-1]], j] = 1
        a_ub = sp.vstack([a_ub, spread]).tocsr()
        b_ub.append(np.array(list(limit.values())))
    res = linprog(
        cost,
        A_ub=a_ub,
        b_ub=np.concatenate(b_ub),
        A_eq=sp.hstack([eq, sp.csr_matrix((m + k, len(cost) - size))]).tocsr(),
        b_eq=rhs,
        bounds=list(zip(low, upper, strict=True)),
        method="highs",
    )
    if res.status:
        raise RuntimeError(f"O/D programme failed: {res.message}")
    f = res.x[:n]
    q = on_edge @ f
    if free_green:
        cap_e = (const + coef @ res.x[-len(g_low) :])[: len(edges)]
    use = sorted(((float(q[i] / cap_e[i]), e) for i, e in enumerate(edges) if cap_e[i] > 0),
                 reverse=True)  # fmt: skip
    names_ub = edges + [f"{a} -> {b}" for a, b in moves]
    prices = sorted(
        (
            (round(-float(y), 2), names_ub[i])
            for i, y in enumerate(res.ineqlin.marginals)
            if y < -0.5 and i < len(names_ub)  # not the rows of `free_green`
        ),
        reverse=True,
    )
    keep = [j for j in range(n) if f[j] > 1.0]
    return ODResult(
        [routes[j] for j in keep],
        [float(f[j]) for j in keep],
        {e: float(q[ix[e]]) for e in counts},
        {e: float(v) for e, v in counts.items()},
        {e: (float(wanted[e]), float(res.x[n + m + i])) for i, e in enumerate(names)},
        use[:10],
        prices,
    )


def flow_xml(
    od: ODResult,
    shape: list[float],
    bin_s: int,
    prefix: str = "od",
    factor: float = 1.0,
    route_shape: dict[int, list[float]] | None = None,
) -> list[str]:
    """Poisson flows per route and time bin; `shape` holds the factor of every bin."""
    out = []
    for b, s in enumerate(shape):
        for j, (r, v) in enumerate(zip(od.routes, od.flows, strict=True)):
            rate = v * factor * (route_shape[j][b] if route_shape and j in route_shape else s)
            if rate < 0.5:
                continue
            out.append(
                f'    <flow id="{prefix}{j}.{b}" type="mix" begin="{b * bin_s}" '
                f'end="{(b + 1) * bin_s}" period="exp({rate / 3600:.7f})" departLane="best" '
                f'departSpeed="max"><route edges="{" ".join(r)}"/></flow>'
            )
    return out


def edge_flow(od: ODResult) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for r, v in zip(od.routes, od.flows, strict=True):
        for e in r:
            out[e] += v
    return dict(out)


def summary(od: ODResult) -> dict[str, Any]:
    return {
        "routes": len(od.routes),
        "total_vph": round(od.total),
        "counts_vph": {k: round(v, 1) for k, v in od.counts.items()},
        "entries_wanted_vph": round(sum(w for w, _ in od.entries.values())),
        "entries_unmet_vph": round(sum(u for _, u in od.entries.values())),
        "shadow_prices": [[k, p] for p, k in od.prices[:8]],
        "tightest_edges": [[e, round(u, 3)] for u, e in od.binding[:5]],
    }
