"""BPR link performance + simple incremental traffic assignment.

BPR:  t = t0 * (1 + alpha * (v / c) ** beta)
alpha/beta default to the classic 0.15 / 4. IE1 owns the final values; they are
module-level so they can be swapped in one place.
"""

from app.models import Link

ALPHA = 0.15
BETA = 4.0


def link_time(link: Link, extra_volume: float = 0.0) -> float:
    ratio = (link.volume_vph + extra_volume) / link.capacity_vph
    return link.t0_s * (1.0 + ALPHA * ratio**BETA)


def route_time(links: list[Link], extra_volume: float = 0.0) -> float:
    return sum(link_time(link, extra_volume) for link in links)


def rank_routes(routes: dict[str, list[Link]]) -> list[dict]:
    """Rank routes by current BPR travel time (fastest first)."""
    out = []
    for rid, links in routes.items():
        out.append(
            {
                "route_id": rid,
                "travel_time_s": round(route_time(links), 2),
                "max_vc_ratio": round(
                    max(link.volume_vph / link.capacity_vph for link in links), 3
                ),
            }
        )
    return sorted(out, key=lambda r: r["travel_time_s"])


def incremental_assignment(
    routes: dict[str, list[Link]], demand_vph: float, increments: int = 20
) -> dict[str, float]:
    """Split demand in small chunks; each chunk goes to the route that is currently
    fastest *including the load already assigned*. Approximates user equilibrium
    and avoids dumping everyone on one 'best' route (the Braess-style herding
    problem from the proposal). Shared links are handled correctly because load
    is accumulated per link.
    """
    chunk = demand_vph / increments
    added: dict[str, float] = {}  # link_id -> assigned volume
    split = {rid: 0.0 for rid in routes}

    def cost(links: list[Link]) -> float:
        return sum(link_time(link, extra_volume=added.get(link.id, 0.0) + chunk) for link in links)

    for _ in range(increments):
        best = min(routes, key=lambda rid: cost(routes[rid]))
        split[best] += chunk
        for link in routes[best]:
            added[link.id] = added.get(link.id, 0.0) + chunk
    return {rid: round(v, 1) for rid, v in split.items()}
