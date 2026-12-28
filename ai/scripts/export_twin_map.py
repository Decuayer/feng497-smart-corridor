#!/usr/bin/env python3
"""Export the street map of izmir_twin_v2 for the dashboard (geometry only, no results).

    python ai/scripts/export_twin_map.py [--check]

`links` are the arterial sections in the order of the `link_speeds` indices of `sim_metrics`
(bridge/live_metrics.py). `routes` are the emergency routes and the named routes of the study.
Road geometry: (c) OpenStreetMap contributors, ODbL
(simulation/network/izmir_twin_v2/ATTRIBUTION.md).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

from corridor_ai.bridge.actions import MIN_LINK_M
from corridor_ai.bridge.live_metrics import arterial_edges
from corridor_ai.bridge.messages import load_lights
from corridor_ai.common.paths import AI_DIR
from corridor_ai.common.registry import load_fixture
from corridor_ai.congestion.evaluate import named_routes, portfolio, sumo_net

OUT = AI_DIR.parent / "dashboard" / "public" / "twin_v2.json"


def build() -> str:
    import libsumo

    fx = load_fixture("izmir_twin_v2_pm_peak_100")
    net = sumo_net(str(fx.net))
    libsumo.start(["sumo", "-n", str(fx.net), "--no-step-log", "true"])

    def line(edge) -> list[float]:
        pts = []
        for x, y in edge.getShape():
            lon, lat = libsumo.simulation.convertGeo(x, y)
            pts += [round(lat, 5), round(lon, 5)]
        return pts

    try:
        links = []
        for i in arterial_edges(net):
            e = net.getEdge(i)
            open_lanes = [ln.getIndex() for ln in e.getLanes() if ln.allows("passenger")]
            links.append({
                "id": i, "name": e.getName() or "", "line": line(e),
                "lanes": open_lanes if e.getLength() >= MIN_LINK_M else [],
                "m": round(e.getLength()),
            })  # fmt: skip
        routes = {
            f"ev:{k}": {"label": label, "line": sum((line(net.getEdge(e)) for e in edges), [])}
            for (k, edges), label in zip(
                fx.corridor_routes.items(), map(portfolio_label, fx.corridor_routes), strict=True
            )
        }
        for k, edges in named_routes(net, fx).items():
            routes[k] = {"label": portfolio()["routes"][k]["label"],
                         "line": sum((line(net.getEdge(e)) for e in edges), [])}  # fmt: skip
        names = light_names(net)
    finally:
        libsumo.close()
    head = {"generated_by": "ai/scripts/export_twin_map.py",
            "attribution": "Road geometry © OpenStreetMap contributors, ODbL"}  # fmt: skip
    rows = ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in links)
    return (json.dumps(head, ensure_ascii=False)[:-1] + ',\n"routes":'
            + json.dumps(routes, ensure_ascii=False, separators=(",", ":"))
            + ',\n"lights":' + json.dumps(names, ensure_ascii=False, separators=(",", ":"))
            + ',\n"links":[\n' + rows + "\n]}\n")  # fmt: skip


def light_names(net) -> dict[str, str]:
    """Readable names ("Street × Street") for the lights without an id in the contracts registry."""
    known, out = load_lights(), {}
    for tls in net.getTrafficLights():
        if tls.getID() in known:
            continue
        links = tls.getConnections()
        streets = [lane.getEdge().getName() for c in links for lane in c[:2]]
        top = [s for s, _ in Counter(s for s in streets if s).most_common(2)]
        out[tls.getID()] = " × ".join(sorted(top)) if top else "unnamed street"
    return dict(sorted(out.items()))


def portfolio_label(corridor: str) -> str:
    rows = portfolio()["routes"].values()
    return next((r["label"] for r in rows if r.get("corridor") == corridor), corridor)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    text = build()
    if args.check:
        if not OUT.exists() or OUT.read_text("utf-8") != text:
            print("out of date: run ai/scripts/export_twin_map.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT} ({len(text) / 1000:.0f} kB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
