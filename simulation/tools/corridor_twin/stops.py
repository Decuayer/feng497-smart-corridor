"""ESHOT stops on the modelled bus routes, from the bus_stop nodes of the OSM extract.

A bus stops in the kerb lane for the dwell time (`<stop>` inside its route, so every consumer of
the routes file sees it). ASSUMPTION: in-lane stops, one fixed dwell time, every line group serves
the stops on its way that are at least `min_spacing_m` apart; OSM has no bay or dwell data.
"""

from __future__ import annotations

import gzip
import math
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def osm_nodes(osm: Path) -> tuple[dict[str, tuple[float, float]], list[dict[str, Any]]]:
    """All node positions (lon, lat) and the bus stops."""
    pos, stops = {}, []
    with gzip.open(osm) as fh:
        for _, el in ET.iterparse(fh):
            if el.tag == "node":
                pos[el.get("id")] = (float(el.get("lon")), float(el.get("lat")))
                tags = {t.get("k"): t.get("v") for t in el.iter("tag")}
                if tags.get("highway") == "bus_stop":
                    stops.append({"id": el.get("id"), "name": tags.get("name", "")})
                el.clear()
    return pos, stops


def projector(net, pos: dict[str, tuple[float, float]]):
    """Affine lon/lat -> net x/y fitted on the junctions that keep their OSM id (no pyproj)."""
    import numpy as np

    rows = [(*pos[n.getID()], *n.getCoord()) for n in net.getNodes() if n.getID() in pos]
    a = np.array(rows)
    mid = a[:, :2].mean(axis=0)
    m = np.column_stack([a[:, :2] - mid, np.ones(len(a))])
    coef, *_ = np.linalg.lstsq(m, a[:, 2:], rcond=None)
    err = np.median(np.hypot(*(m @ coef - a[:, 2:]).T))
    if err > 3:
        raise RuntimeError(f"stop projection: median error {err:.1f} m")
    return lambda lon, lat: tuple(np.array([lon - mid[0], lat - mid[1], 1.0]) @ coef)


def stops_on_route(
    net, edges: list[str], points: list[dict[str, Any]], max_dist_m: float, min_spacing_m: float
) -> list[dict[str, Any]]:
    """Stops beside the kerb lane (right-hand side) along a route, in driving order."""
    import sumolib

    found, done, offset = [], set(), 0.0
    for e in edges:
        edge = net.getEdge(e)
        lane = next((ln for ln in edge.getLanes() if ln.allows("bus")), None)
        if lane is not None and edge.getLength() >= 30:
            shape = lane.getShape()
            for p in points:
                if p["id"] in done:
                    continue
                at, dist = sumolib.geomhelper.polygonOffsetAndDistanceToPoint(p["xy"], shape)
                if dist > max_dist_m:
                    continue
                x, y = sumolib.geomhelper.positionAtShapeOffset(shape, at)
                x2, y2 = sumolib.geomhelper.positionAtShapeOffset(shape, max(at - 2, 0))
                if math.hypot(x - x2, y - y2) < 0.1:
                    continue
                side = (x - x2) * (p["xy"][1] - y) - (y - y2) * (p["xy"][0] - x)
                if side > 0:  # left of the driving direction: the other carriageway's stop
                    continue
                end = min(max(at, 14.0), edge.getLength() - 2)
                done.add(p["id"])
                found.append({**p, "lane": lane.getID(), "end": round(end, 1), "s": offset + end})
        offset += edge.getLength()
    out: list[dict[str, Any]] = []
    for f in sorted(found, key=lambda f: f["s"]):
        if not out or f["s"] - out[-1]["s"] >= min_spacing_m:
            out.append(f)
    return out


def stop_elements(stops: list[dict[str, Any]], dwell_s: float) -> str:
    return "".join(
        f'<stop {"parking=" + chr(34) + "true" + chr(34) + " " if s.get("bay") else ""}'
        f'lane="{s["lane"]}" endPos="{s["end"]}" duration="{dwell_s:g}"/>'
        for s in stops
    )
