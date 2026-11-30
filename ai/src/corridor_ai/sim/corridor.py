"""Corridor route through a sequence of traffic lights (sumolib only, no simulation).

``corridor_route`` finds the shortest route that passes through the given lights
in order. It chooses one controlled link (incoming edge -> outgoing edge) per
light with dynamic programming over the link choices and joins them with
shortest paths. Used by ai/scripts/build_osm_corridor.py and the real-network
onboarding kit (corridor_ai.onboarding).
"""

from __future__ import annotations


def _links(net, tls_id: str) -> list[tuple[str, str]]:
    return sorted(
        {
            (i.getEdge().getID(), o.getEdge().getID())
            for i, o, _ in net.getTLS(tls_id).getConnections()
        }
    )


def _shortest(net, a: str, b: str):
    if a == b:  # same edge: count it once, like getShortestPath counts both end edges
        return [a], net.getEdge(a).getLength()
    path, cost = net.getShortestPath(net.getEdge(a), net.getEdge(b))
    return ([e.getID() for e in path], cost) if path else (None, float("inf"))


def corridor_route(net, tls_order: list[str]) -> tuple[float, list[str]]:
    length = {e.getID(): e.getLength() for e in net.getEdges()}
    best = {
        link: (length[link[0]] + length[link[1]], list(link)) for link in _links(net, tls_order[0])
    }
    for tls in tls_order[1:]:
        nxt = {}
        for link in _links(net, tls):
            cand = None
            for prev, (cost, path) in best.items():
                seg, seg_cost = _shortest(net, prev[1], link[0])
                if seg is None:
                    continue
                total = cost + seg_cost - length[prev[1]] + length[link[1]]
                if cand is None or total < cand[0]:
                    cand = (total, path + seg[1:] + [link[1]])
            if cand:
                nxt[link] = cand
        if not nxt:
            raise RuntimeError(f"no route reaches {tls}")
        best = nxt
    return min(best.values())


def lights_on_route(net, edges: list[str]) -> list[str]:
    seq: list[str] = []
    for a, b in zip(edges, edges[1:], strict=False):
        for conn in net.getEdge(a).getOutgoing().get(net.getEdge(b), []):
            tls = conn.getTLSID()
            if tls and (not seq or seq[-1] != tls):
                seq.append(tls)
    return seq
