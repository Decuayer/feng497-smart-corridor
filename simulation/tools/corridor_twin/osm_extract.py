"""Compose the OSM input of a twin: a pinned core extract plus chosen roads around it.

The core extract stays the source of every way it holds, so the patches of the earlier twin keep
their ids. From a wider extract only these are added:

* `areas`: the roads in a box, all drivable classes or only some;
* `feeders`: the main road from a point outside to a point in the core and back, found on the OSM
  graph, so that vehicles queue on the real street instead of "waiting to enter" at the edge of
  the map. Side roads of a feeder are left out: it stores and delivers traffic, its own junctions
  are not modelled (ASSUMPTION).
"""

from __future__ import annotations

import copy
import gzip
import heapq
import io
import math
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

CLASSES = ("trunk", "primary", "secondary", "tertiary", "unclassified", "residential")
SPEED = dict(zip(CLASSES, (70, 50, 45, 35, 20, 15), strict=True))  # km/h, only to rank paths
OTHER_STREET = 4.0  # a street that is not named in the feeder counts this many times its time

Point = tuple[float, float]


def _read(path: Path) -> ET.Element:
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as f:
            return ET.parse(f).getroot()
    return ET.parse(path).getroot()


def _tags(el: ET.Element) -> dict[str, str]:
    return {t.get("k", ""): t.get("v", "") for t in el.iter("tag")}


def _refs(way: ET.Element) -> list[str]:
    return [nd.get("ref", "") for nd in way.iter("nd")]


def road_class(tags: dict[str, str]) -> str:
    return tags.get("highway", "").removesuffix("_link")


def metres(a: Point, b: Point) -> float:
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return 111_320 * math.hypot(a[0] - b[0], (a[1] - b[1]) * k)


class Roads:
    """Directed graph of the drivable ways; every arc knows its way and position in it."""

    def __init__(self, root: ET.Element) -> None:
        self.pos = {
            n.get("id", ""): (float(n.get("lat", 0)), float(n.get("lon", 0)))
            for n in root.iter("node")
        }
        self.ways = {
            w.get("id", ""): w for w in root.iter("way") if road_class(_tags(w)) in CLASSES
        }
        self.arcs: dict[str, list[tuple[str, float, str, str, int]]] = {}
        for wid, w in self.ways.items():
            t, refs = _tags(w), _refs(w)
            oneway = t.get("oneway") or ("yes" if t.get("junction") == "roundabout" else "no")
            for i, (a, b) in enumerate(zip(refs, refs[1:], strict=False)):
                if a not in self.pos or b not in self.pos:
                    continue
                s = metres(self.pos[a], self.pos[b]) / SPEED[road_class(t)]
                name = t.get("name", "")
                if oneway != "-1":
                    self.arcs.setdefault(a, []).append((b, s, name, wid, i))
                if oneway in ("no", "-1"):
                    self.arcs.setdefault(b, []).append((a, s, name, wid, i))

    def near(self, p: Point, only: set[str] | None = None) -> set[str]:
        """Nodes within 90 m: a dual carriageway has one roadway per direction."""
        found = {n for n, q in self.pos.items() if metres(q, p) < 90}
        return found & only if only is not None else found

    def path(self, starts: set[str], ends: set[str], streets: list[str]) -> list[tuple[str, int]]:
        """(way, segment) along the best way from one of `starts` to one of `ends`."""
        best = {n: 0.0 for n in starts}
        back: dict[str, tuple[str, str, int]] = {}
        heap = [(0.0, n) for n in sorted(starts)]
        done = set()
        while heap:
            d, n = heapq.heappop(heap)
            if n in done:
                continue
            done.add(n)
            if n in ends:
                out = []
                while n in back:
                    n, wid, i = back[n]
                    out.append((wid, i))
                return out[::-1]
            for b, s, name, wid, i in self.arcs.get(n, []):
                c = d + s * (1.0 if name in streets else OTHER_STREET)
                if c < best.get(b, math.inf):
                    best[b], back[b] = c, (n, wid, i)
                    heapq.heappush(heap, (c, b))
        raise ValueError("no road between the two points of the feeder")

    def cut(self, wid: str, first: int, last: int) -> ET.Element:
        """The way reduced to the segments first..last."""
        way = copy.deepcopy(self.ways[wid])
        for i, nd in enumerate(list(way.iter("nd"))):
            if not first <= i <= last + 1:
                way.remove(nd)
        return way


def _area_ways(roads: Roads, area: dict[str, Any]) -> list[str]:
    south, west, north, east = area["box"]

    def inside(p: Point) -> bool:
        return south <= p[0] <= north and west <= p[1] <= east

    return [
        wid
        for wid, w in roads.ways.items()
        if road_class(_tags(w)) in area.get("classes", CLASSES)
        and any(inside(roads.pos[r]) for r in _refs(w) if r in roads.pos)
    ]


def compose(core: Path, wide: Path, spec: dict[str, Any], out: Path) -> dict[str, int]:
    """Write the combined extract; returns the metres of road each area and feeder added."""
    base, more = _read(core), _read(wide)
    have = {(e.tag, e.get("id")) for e in base if e.get("id")}
    roads = Roads(more)
    core_nodes = {r for w in Roads(base).ways.values() for r in _refs(w)}
    use: dict[str, tuple[int, int]] = {}
    added: dict[str, int] = {}

    def take(source: str, wid: str, first: int, last: int) -> None:
        if ("way", wid) in have:
            return
        a, b = use.get(wid, (first, last))
        use[wid] = (min(a, first), max(b, last))
        added.setdefault(source, 0)

    for area in spec.get("areas") or []:
        for wid in _area_ways(roads, area):
            take(area["name"], wid, 0, len(_refs(roads.ways[wid])) - 2)
    for f in spec.get("feeders") or []:
        a, b = roads.near(tuple(f["outside"])), roads.near(tuple(f["core"]), core_nodes)
        for p, q in ((a, b), (b, a)):
            for wid, i in roads.path(p, q, f["streets"]):
                take(f["name"], wid, i, i)
                if wid in use:
                    pts = _refs(roads.ways[wid])[i : i + 2]
                    added[f["name"]] += round(metres(roads.pos[pts[0]], roads.pos[pts[1]]))
    ways = [roads.cut(wid, a, b) for wid, (a, b) in use.items()]
    nodes = {r for w in ways for r in _refs(w)}
    extra = [n for n in more.iter("node") if n.get("id") in nodes]
    extra = [n for n in extra if ("node", n.get("id")) not in have]
    root = ET.Element("osm", base.attrib)
    everything = list(base) + extra + ways
    for tag in ("note", "meta", "node", "way", "relation"):
        part = [e for e in everything if e.tag == tag]
        if tag not in ("note", "meta"):
            part.sort(key=lambda e: int(e.get("id", 0)))
        root.extend(part)
    buf = io.BytesIO()
    ET.ElementTree(root).write(buf, encoding="utf-8", xml_declaration=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as f:
        f.write(buf.getvalue())
    return added
