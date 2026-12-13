#!/usr/bin/env python3
"""Draw a SUMO junction with edge ids, lane_map.json ids and a camera's position and view.

    .venv/bin/python scripts/render_junction.py alsancak_station tekel-meydani \
        --heading 35 --out ../data/raw/edge_review/alsancak_station_sumo.png

Reads the SUMO fixture named in lane_map.json (read only) and the camera registry. The view
direction (`--heading`, degrees from north) and the 60 degree field of view are drawn as given:
ASSUMPTION, they are estimated from the picture, not measured. Needs matplotlib.
"""

import argparse
import gzip
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from corridor_edge import paths  # noqa: E402
from corridor_edge.cameras.registry import load_registry  # noqa: E402

LANE_MAP = paths.REPO / "shared" / "contracts" / "registry" / "lane_map.json"


def utm(lat: float, lon: float, zone: int) -> tuple[float, float]:
    """WGS84 to UTM (northern hemisphere), the standard series; no pyproj needed."""
    a, f, k0 = 6378137.0, 1 / 298.257223563, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    phi, lam = math.radians(lat), math.radians(lon)
    lam0 = math.radians(zone * 6 - 183)
    n = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    t, c = math.tan(phi) ** 2, ep2 * math.cos(phi) ** 2
    big_a = math.cos(phi) * (lam - lam0)
    m = a * (
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * phi
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * phi)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * phi)
        - (35 * e2**3 / 3072) * math.sin(6 * phi)
    )
    x = k0 * n * (big_a + (1 - t + c) * big_a**3 / 6) + 500000
    y = k0 * (m + n * math.tan(phi) * (big_a**2 / 2 + (5 - t + 9 * c + 4 * c**2) * big_a**4 / 24))
    return x, y


def shape(element) -> list[tuple[float, float]]:
    return [tuple(map(float, p.split(","))) for p in element.get("shape").split()]


def back_along(pts: list[tuple[float, float]], metres: float) -> tuple[float, float]:
    """The point `metres` before the end of a polyline (or its start, if it is shorter)."""
    left = metres
    for (ax, ay), (bx, by) in zip(reversed(pts[:-1]), reversed(pts[1:]), strict=True):
        step = math.hypot(bx - ax, by - ay)
        if step >= left:
            k = left / step
            return bx + k * (ax - bx), by + k * (ay - by)
        left -= step
    return pts[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("intersection")
    parser.add_argument("camera")
    parser.add_argument("--heading", type=float, required=True, help="view direction, degrees")
    parser.add_argument("--radius", type=float, default=60.0, help="metres around the junction")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    lane_map = json.loads(LANE_MAP.read_text("utf-8"))
    ids = lane_map["intersections"][args.intersection]
    by_lane = {v["sumo_lane_id"]: k for k, v in ids.items()}
    net = paths.REPO / lane_map["fixture"] / "osm.net.xml.gz"
    root = ET.parse(gzip.open(net)).getroot()
    loc = root.find("location")
    zone = int(next(p for p in loc.get("projParameter").split() if p.startswith("+zone="))[6:])
    ox, oy = map(float, loc.get("netOffset").split(","))
    # The junction: the traffic light all mapped lanes lead to.
    first = next(iter(by_lane))
    edge_of = {e.get("id"): e for e in root.iter("edge")}
    junction_id = edge_of[first.rsplit("_", 1)[0]].get("to")
    junction = next(j for j in root.iter("junction") if j.get("id") == junction_id)
    jx, jy = float(junction.get("x")), float(junction.get("y"))
    camera = load_registry(paths.REGISTRY).by_id()[args.camera]
    cx, cy = utm(camera.lat, camera.lon, zone)
    cx, cy = cx + ox, cy + oy

    fig, ax = plt.subplots(figsize=(11, 11), dpi=110)
    if junction.get("shape"):
        ax.fill(*zip(*shape(junction), strict=True), color="#dddddd", zorder=1)
    turns: dict[str, list[str]] = {}
    for c in root.iter("connection"):
        if not c.get("from", ":").startswith(":") and c.get("via"):
            target = edge_of[c.get("to")]
            turns.setdefault(f"{c.get('from')}_{c.get('fromLane')}", []).append(
                f"{c.get('dir')}->{target.get('name') or c.get('to')}"
            )
    legend, number = [], 0
    near = lambda pts: any(math.hypot(x - jx, y - jy) < args.radius for x, y in pts)  # noqa: E731
    for edge in root.iter("edge"):
        internal = edge.get("function") == "internal"
        for lane in edge.findall("lane"):
            pts = shape(lane)
            if not near(pts):
                continue
            xs, ys = zip(*pts, strict=True)
            mapped = lane.get("id") in by_lane
            ax.plot(
                xs,
                ys,
                color="#bbbbbb" if internal else ("#d62728" if mapped else "#555555"),
                lw=0.6 if internal else (2.2 if mapped else 1.2),
                zorder=2,
            )
            if internal:
                continue
            into = edge.get("to") == junction_id
            if into or edge.get("from") == junction_id:  # arrow in the driving direction
                (ax_, ay_), (bx, by) = pts[-2], pts[-1]
                ax.annotate(
                    "",
                    (bx, by),
                    (ax_ + 0.7 * (bx - ax_), ay_ + 0.7 * (by - ay_)),
                    arrowprops={"arrowstyle": "->", "color": "#333333"},
                    zorder=3,
                )
            if into:
                number += 1
                label = by_lane.get(lane.get("id"), "not in lane_map")
                x, y = back_along(pts, 12 + 4 * int(lane.get("index")))
                colour = "#d62728" if lane.get("id") in by_lane else "#333333"
                ax.text(
                    x,
                    y,
                    str(number),
                    fontsize=9,
                    color="white",
                    ha="center",
                    va="center",
                    zorder=7,
                    bbox={"boxstyle": "circle", "fc": colour, "ec": "none"},
                )
                where = f"{edge.get('name') or 'no name'}, {len(edge.findall('lane'))} lane(s)"
                ways = ", ".join(turns.get(lane.get("id"), []))
                legend.append(f"{number}: {lane.get('id')} = {label}  ({where}; {ways})")
        if not internal and edge.get("name") and edge.get("to") == junction_id:
            pts = shape(edge.find("lane"))
            if near(pts):
                x, y = back_along(pts, args.radius * 0.7)
                ax.text(
                    x,
                    y,
                    edge.get("name"),
                    fontsize=8,
                    style="italic",
                    color="#1f4e79",
                    zorder=4,
                    clip_on=True,
                )
    # Camera, view direction and an assumed 60 degree field of view.
    ax.plot(cx, cy, "o", ms=10, color="#2ca02c", zorder=6)
    for spread, style in ((0, "-"), (-30, ":"), (30, ":")):
        h = math.radians(args.heading + spread)
        ax.plot(
            [cx, cx + 45 * math.sin(h)],
            [cy, cy + 45 * math.cos(h)],
            style,
            color="#2ca02c",
            lw=2,
            zorder=6,
        )
    ax.text(
        cx + 2,
        cy - 4,
        f"{args.camera}\nview {args.heading:g} deg (ASSUMPTION)",
        fontsize=9,
        color="#2ca02c",
        ha="left",
        va="top",
        zorder=8,
        bbox={"fc": "white", "ec": "none", "alpha": 0.8},
    )
    ax.annotate(
        "N",
        (jx + args.radius * 0.85, jy + args.radius * 0.95),
        (jx + args.radius * 0.85, jy + args.radius * 0.75),
        arrowprops={"arrowstyle": "-|>"},
        ha="center",
        fontsize=12,
    )
    ax.set_xlim(jx - args.radius, jx + args.radius)
    ax.set_ylim(jy - args.radius, jy + args.radius)
    ax.set_aspect("equal")
    ax.set_title(
        f"{args.intersection} ({junction_id}) in {lane_map['fixture']}\n"
        "red = lanes in lane_map.json; arrows = driving direction",
        fontsize=10,
    )
    ax.text(
        0.01,
        0.01,
        "incoming lanes (dir: s straight, l/L left, r right):\n" + "\n".join(legend),
        transform=ax.transAxes,
        fontsize=8,
        va="bottom",
        zorder=8,
        family="monospace",
        bbox={"fc": "white", "ec": "#999999", "alpha": 0.9},
    )
    ax.set_xlabel("x (m, SUMO)")
    ax.set_ylabel("y (m, SUMO)")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out, bbox_inches="tight")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
