"""Signalised junctions and bus stops from OpenStreetMap (Overpass), cached locally.

The raw Overpass answers stay in data/raw/osm/ (gitignored). What the pilot analysis commits is
derived from them and carries the ODbL attribution (ATTRIBUTION). Only the analysis command
contacts Overpass, once, and only when the cache is missing or `refresh` is asked for: never
the tests, never CI.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from corridor_edge.cameras.geo import haversine_m

log = logging.getLogger("corridor_edge.pilot")

ATTRIBUTION = (
    "Signalised junctions, street names and bus stops: © OpenStreetMap contributors, "
    "available under the Open Database Licence (ODbL) 1.0, https://www.openstreetmap.org/copyright"
)
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
# Generic client name on purpose: no personal data in requests to outside services.
USER_AGENT = "izmir-smart-corridor-pilot-analysis/0.1 (student project)"
ROADS = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street"
MAJOR = ("motorway", "trunk", "primary", "secondary", "tertiary")


@dataclass(frozen=True)
class Bbox:
    south: float
    west: float
    north: float
    east: float

    def overpass(self) -> str:
        return f"{self.south},{self.west},{self.north},{self.east}"

    def contains(self, lat: float, lon: float) -> bool:
        return self.south <= lat <= self.north and self.west <= lon <= self.east

    def pad_m(self, metres: float) -> Bbox:
        dlat = metres / 111_320
        dlon = metres / (111_320 * 0.78)  # cos(38.4°) ≈ 0.78
        return Bbox(self.south - dlat, self.west - dlon, self.north + dlat, self.east + dlon)

    def rounded(self, digits: int = 5) -> Bbox:
        return Bbox(*(round(v, digits) for v in (self.south, self.west, self.north, self.east)))

    def as_list(self) -> list[float]:
        return [self.south, self.west, self.north, self.east]


def signals_query(bbox: Bbox) -> str:
    """Signal nodes, the road ways through them (names, classes) and bus stops."""
    b = bbox.overpass()
    return (
        "[out:json][timeout:120];"
        f'(node["highway"="traffic_signals"]({b});)->.s;'
        f'way(bn.s)["highway"~"^({ROADS})(_link)?$"]->.w;'
        f'node["highway"="bus_stop"]({b})->.b;'
        ".s out body;.w out body;.b out body;"
    )


def roads_query(bbox: Bbox) -> str:
    """Drivable roads with geometry, to size a SUMO extension box."""
    return (
        "[out:json][timeout:90];"
        f'way["highway"~"^({ROADS})(_link)?$"]({bbox.overpass()});out geom;'
    )


def fetch(query: str, cache: Path, refresh: bool = False, client=None) -> dict:
    """The Overpass answer for `query`, from `cache` when it is there."""
    if cache.exists() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))
    import httpx

    log.info("asking Overpass (%s)", cache.name)
    own = client is None
    client = client or httpx.Client(timeout=180, headers={"User-Agent": USER_AGENT})
    try:
        for attempt in range(3):
            response = client.post(OVERPASS_URL, data={"data": query})
            if response.status_code in (429, 502, 503, 504) and attempt < 2:
                time.sleep(30 * (attempt + 1))  # Overpass asks for patience, not retries
                continue
            response.raise_for_status()
            break
    finally:
        if own:
            client.close()
    data = response.json()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


@dataclass
class Junction:
    """One signalised junction: OSM signal nodes within `join_m` of each other, joined."""

    id: str
    lat: float
    lon: float
    node_ids: list[int]
    names: list[str] = field(default_factory=list)
    road_classes: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return " × ".join(self.names[:2]) if self.names else f"OSM junction {self.node_ids[0]}"

    @property
    def major(self) -> bool:
        return any(c.removesuffix("_link") in MAJOR for c in self.road_classes)


def junctions_from(data: dict, join_m: float = 60.0) -> tuple[list[Junction], list[tuple]]:
    """(junctions, bus stops as (lat, lon)). Nodes closer than `join_m` (single linkage)
    become one junction, as a SUMO `--junctions.join` would roughly do. Deterministic."""
    signals = sorted(
        (e for e in data["elements"] if e["type"] == "node" and _tag(e, "traffic_signals")),
        key=lambda e: e["id"],
    )
    stops = sorted(
        (e["lat"], e["lon"])
        for e in data["elements"]
        if e["type"] == "node" and e.get("tags", {}).get("highway") == "bus_stop"
    )
    ways = [e for e in data["elements"] if e["type"] == "way"]
    by_node: dict[int, list[dict]] = {}
    for way in ways:
        for node in way.get("nodes", []):
            by_node.setdefault(node, []).append(way)
    parent = list(range(len(signals)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # Grid buckets: a pair search over a few thousand nodes stays fast.
    cell = join_m / 111_320
    grid: dict[tuple[int, int], list[int]] = {}
    for i, s in enumerate(signals):
        key = (int(s["lat"] / cell), int(s["lon"] / (cell / 0.78)))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((key[0] + dx, key[1] + dy), []):
                    o = signals[j]
                    if haversine_m(s["lat"], s["lon"], o["lat"], o["lon"]) <= join_m:
                        parent[root(i)] = root(j)
        grid.setdefault(key, []).append(i)
    groups: dict[int, list[dict]] = {}
    for i, s in enumerate(signals):
        groups.setdefault(root(i), []).append(s)
    out = []
    for members in groups.values():
        ids = sorted(m["id"] for m in members)
        names: dict[str, int] = {}
        classes: set[str] = set()
        for m in members:
            for way in by_node.get(m["id"], []):
                tags = way.get("tags", {})
                if tags.get("name"):
                    names[tags["name"]] = names.get(tags["name"], 0) + 1
                classes.add(tags.get("highway", ""))
        lat = sum(m["lat"] for m in members) / len(members)
        lon = sum(m["lon"] for m in members) / len(members)
        out.append(
            Junction(
                id=f"osm_{ids[0]}",
                lat=round(lat, 6),
                lon=round(lon, 6),
                node_ids=ids,
                names=sorted(names, key=lambda n: (-names[n], n)),
                road_classes=sorted(c for c in classes if c),
            )
        )
    return sorted(out, key=lambda j: j.id), stops


def _tag(element: dict, value: str) -> bool:
    return element.get("tags", {}).get("highway") == value


def road_stats(data: dict) -> dict:
    """Size of a road network from an Overpass `out geom` answer: ways, km, by class."""
    km: dict[str, float] = {}
    ways = 0
    for e in data["elements"]:
        if e["type"] != "way" or "geometry" not in e:
            continue
        ways += 1
        g = e["geometry"]
        length = sum(
            haversine_m(a["lat"], a["lon"], b["lat"], b["lon"])
            for a, b in zip(g, g[1:], strict=False)
        )
        cls = e.get("tags", {}).get("highway", "other").removesuffix("_link")
        km[cls] = km.get(cls, 0.0) + length / 1000
    return {
        "ways": ways,
        "road_km": round(sum(km.values()), 1),
        "km_by_class": {k: round(v, 1) for k, v in sorted(km.items())},
    }
