#!/usr/bin/env python3
"""sumo-gui screenshots of osm_alsancak_v1 for the lane/signal review (Phase 4).

    python ai/scripts/screenshots_osm_v1.py [--only cankaya ...] [--size 1800 1400]

Writes to ai/sim_fixtures/osm_alsancak_v1/docs/:

* ``pilot_<id>.png``: each of the six named intersections, zoomed to its approaches:
  lane borders, lane-end arrows (the turn movements of every lane), every signal
  link's TLS index (red numbers, as in the lane audit and the program states) and
  street names; ``pilot_<id>_ids.png`` shows edge ids instead of street names;
* ``overview.png`` (matplotlib, from the .net.xml): every traffic light marked
  (pilot names; the others numbered as in ``docs/lights.md``), corridor routes
  highlighted (blue: alsancak_to_konak, orange: konak_to_alsancak).

Needs a display (sumo-gui). Static network view, no traffic.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import sumolib

from corridor_ai.common.paths import FIXTURE_DIR
from corridor_ai.common.registry import load_fixture

V1 = FIXTURE_DIR / "osm_alsancak_v1"
DOCS = V1 / "docs"
PILOTS = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"]
ROUTE_COLORS = {"alsancak_to_konak": (30, 90, 220, 170), "konak_to_alsancak": (240, 130, 0, 170)}

VIEW = """<viewsettings>
  <scheme name="review">
    <background backgroundColor="235,235,235" showGrid="0"/>
    <edges laneEdgeMode="0" laneShowBorders="1" showLinkDecals="1" showLinkRules="1"
           showRails="1" hideConnectors="0" widthExaggeration="1"
           edgeName_show="{ids}" edgeName_size="{fs}" edgeName_color="0,0,170"
           edgeName_constantSize="1"
           streetName_show="{names}" streetName_size="{fs}" streetName_color="70,70,70"
           streetName_constantSize="1"/>
    <junctions junctionMode="0" drawLinkTLIndex_show="{tl}" drawLinkTLIndex_size="{fs}"
               drawLinkTLIndex_color="200,0,0" drawLinkTLIndex_constantSize="1"
               drawLinkJunctionIndex_show="0" junctionID_show="0" junctionName_show="0"
               drawShape="1" drawCrossingsAndWalkingareas="1"/>
    <polys polyName_show="0"/>
  </scheme>
  <delay value="0"/>
</viewsettings>
"""


def bounds(net, tid: str, margin: float) -> tuple[float, float, float, float]:
    """Square box around the light's junction(s) and the lane ends of its links."""
    xs, ys = [], []
    for in_lane, out_lane, _ in net.getTLS(tid).getConnections():
        for x, y in in_lane.getShape()[-1:] + out_lane.getShape()[:1]:
            xs.append(x)
            ys.append(y)
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    half = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 + margin
    return cx - half, cy - half, cx + half, cy + half


def approach_boxes(net, tid: str, half: float = 18.0):
    """(edge id, box) per incoming approach: the last ~30 m before the stop line."""
    ends = {}
    for in_lane, _, _ in net.getTLS(tid).getConnections():
        e = in_lane.getEdge()
        ends.setdefault(e.getID(), []).extend(in_lane.getShape()[-1:])
    out = []
    for eid, pts in sorted(ends.items()):
        e = net.getEdge(eid)
        (x0, y0), (x1, y1) = e.getShape()[-2], e.getShape()[-1]
        d = math.hypot(x1 - x0, y1 - y0) or 1.0
        cx = sum(p[0] for p in pts) / len(pts) - (x1 - x0) / d * 10
        cy = sum(p[1] for p in pts) / len(pts) - (y1 - y0) / d * 10
        out.append((eid, (cx - half, cy - half * 0.62, cx + half, cy + half * 0.62)))
    return out


class Gui:
    """One sumo-gui instance per view-settings variant (settings load at start)."""

    n = 0

    def __init__(self, net_file: Path, settings: str, size: tuple[int, int]):
        import traci

        Gui.n += 1
        self.f = DOCS / f"_view_{Gui.n}.xml"
        self.f.write_text(settings)
        self.label = f"shot{Gui.n}"
        self.size = size
        traci.start(
            [
                "sumo-gui",
                "-n",
                str(net_file),
                "--gui-settings-file",
                str(self.f),
                "--start",
                "--quit-on-end",
                "--no-warnings",
                "--window-size",
                f"{size[0]},{size[1]}",
                "--end",
                "1000000",
            ],
            label=self.label,
        )
        self.t = traci.getConnection(self.label)
        self.view = self.t.gui.getIDList()[0]
        (x0, y0), (x1, y1) = self.t.gui.getBoundary(self.view)
        self.aspect = (x1 - x0) / (y1 - y0)  # canvas width / height

    def shot(self, box, out: Path) -> None:
        self.t.gui.setBoundary(self.view, *box)
        self.t.simulationStep()
        self.t.gui.screenshot(self.view, str(out))  # canvas size
        self.t.simulationStep()  # the screenshot is taken at the next step
        print("wrote", out.relative_to(V1))

    def close(self) -> None:
        self.t.close()
        self.f.unlink(missing_ok=True)


def overview(net, fx) -> None:
    """Map of the whole network (matplotlib, from the .net.xml): every light marked,
    corridor routes highlighted. Also writes docs/lights.md (mark -> TLS id)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    inv = {v: k for k, v in fx.agents.items()}
    route_edges = {n: set(e) for n, e in fx.corridor_routes.items()}
    on_route = {
        c.getTLSID()
        for n, es in fx.corridor_routes.items()
        for a, b in zip(es, es[1:], strict=False)
        for c in net.getEdge(a).getOutgoing().get(net.getEdge(b), [])
        if c.getTLSID()
    }
    fig, ax = plt.subplots(figsize=(13, 13), dpi=150)
    for e in net.getEdges():
        if not e.allows("passenger"):
            continue
        xs, ys = zip(*e.getShape(), strict=True)
        ax.plot(xs, ys, color="#b8b8b8", lw=0.4 + 0.35 * e.getLaneNumber(), zorder=1)
    for name, es in route_edges.items():
        col = [c / 255 for c in ROUTE_COLORS[name][:3]]
        for eid in es:
            xs, ys = zip(*net.getEdge(eid).getShape(), strict=True)
            ax.plot(
                xs,
                ys,
                color=col,
                lw=5 if name == "konak_to_alsancak" else 2.5,
                alpha=0.75,
                zorder=2,
                solid_capstyle="round",
            )
    lights = sorted(net.getTrafficLights(), key=lambda t: (t.getID() not in inv, t.getID()))
    rows = [
        "# Traffic lights in osm_alsancak_v1 (marks as in overview.png)",
        "",
        "Corridor = on at least one corridor route (controlled in mode `corridor`); "
        "every light is controlled in mode `network`.",
        "",
        "| Mark | TLS id | On corridor | Junction node(s) | Links |",
        "|---|---|---|---|---|",
    ]
    k = 0
    for t in lights:
        nodes = sorted(
            {c[0].getEdge().getToNode() for c in t.getConnections()}, key=lambda n: n.getID()
        )
        x = sum(n.getCoord()[0] for n in nodes) / len(nodes)
        y = sum(n.getCoord()[1] for n in nodes) / len(nodes)
        pilot = t.getID() in inv
        if pilot:
            mark = inv[t.getID()]
        else:
            k += 1
            mark = f"L{k:02d}"
        corr = t.getID() in on_route
        ax.scatter(
            [x],
            [y],
            s=150 if pilot else 70,
            zorder=4,
            edgecolors="black",
            linewidths=0.8,
            c="#d62728" if pilot else ("#9467bd" if corr else "white"),
            marker="s" if pilot else "o",
        )
        ax.annotate(
            mark,
            (x, y),
            xytext=(6, 5),
            textcoords="offset points",
            zorder=5,
            fontsize=10 if pilot else 8,
            fontweight="bold" if pilot else "normal",
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8),
        )
        rows.append(
            f"| {mark} | `{t.getID()}` | {'yes' if corr else 'no'} | "
            f"{', '.join(f'`{n.getID()}`' for n in nodes)} | {len(t.getConnections())} |"
        )
    ax.plot(
        [],
        [],
        color=[c / 255 for c in ROUTE_COLORS["alsancak_to_konak"][:3]],
        lw=2.5,
        label="corridor alsancak_to_konak",
    )
    ax.plot(
        [],
        [],
        color=[c / 255 for c in ROUTE_COLORS["konak_to_alsancak"][:3]],
        lw=5,
        label="corridor konak_to_alsancak (KPI route)",
    )
    ax.scatter(
        [], [], s=150, c="#d62728", marker="s", edgecolors="black", label="named pilot (mode six)"
    )
    ax.scatter(
        [], [], s=70, c="#9467bd", edgecolors="black", label="other light on a corridor route"
    )
    ax.scatter([], [], s=70, c="white", edgecolors="black", label="other light (mode network only)")
    ax.legend(loc="lower right", fontsize=9, framealpha=0.9)
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title(
        "osm_alsancak_v1: traffic lights and corridor routes (PLACEHOLDER fixture)\n"
        "Map data © OpenStreetMap contributors, ODbL 1.0",
        fontsize=11,
    )
    fig.tight_layout()
    fig.savefig(DOCS / "overview.png")
    plt.close(fig)
    (DOCS / "lights.md").write_text("\n".join(rows) + "\n", "utf-8")
    print("wrote", (DOCS / "overview.png").relative_to(V1))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--only", nargs="+", default=None, help="pilot ids (default: all + overview)")
    p.add_argument("--size", nargs=2, type=int, default=(1400, 860))
    p.add_argument("--font", type=int, default=110, help="text size in the junction views")
    a = p.parse_args(argv)
    (DOCS / "approaches").mkdir(parents=True, exist_ok=True)
    fx = load_fixture("osm_corridor_v1")
    net = sumolib.net.readNet(str(fx.net), withPrograms=True)
    size = tuple(a.size)
    targets = a.only or PILOTS
    # text sizes scale with the zoom: large for the junction views, small for close-ups
    variants = [
        ("", dict(ids=0, names=1, tl=0, fs=a.font), False),
        ("_ids", dict(ids=1, names=0, tl=0, fs=a.font), False),
        ("approach", dict(ids=0, names=0, tl=1, fs=40), True),
    ]
    for suffix, opts, close_up in variants:
        g = Gui(fx.net, VIEW.format(**opts), size)
        try:
            for cid in targets:
                tid = fx.agents[cid]
                if not close_up:
                    g.shot(bounds(net, tid, 12), DOCS / f"pilot_{cid}{suffix}.png")
                    continue
                for k, (edge, box) in enumerate(approach_boxes(net, tid), 1):
                    g.shot(box, DOCS / "approaches" / f"{cid}_{k}_{edge.replace('#', '_')}.png")
        finally:
            g.close()
    if a.only is None:
        overview(net, fx)
    return 0


if __name__ == "__main__":
    sys.exit(main())
