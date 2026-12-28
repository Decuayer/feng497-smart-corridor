"""Pilot expansion analysis: which other signalised junctions could become pilots?

A PROPOSAL only. Nothing here changes simulation/, analysis/ or shared/contracts/intersections.yaml.
Deterministic for the same inputs (tested on a fixture). The score is a weighted sum of six
criteria in [0, 1]; weights and limits come from configs/pilot_scoring.yaml.

Criteria (default weights, decided by Demir 2026-12-14):
  coverage      30 %  camera coverage x measured availability
  view          15 %  view quality / verification
  traffic       15 %  observed vehicles per picture (fleet runs; neutral 0.5 without data)
  connectivity  25 %  distance to the current network (green-wave extension)
  neighbours    10 %  other signalised junctions nearby
  data           5 %  ESHOT bus stops nearby, IZUM camera present
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field

from corridor_edge.cameras.geo import haversine_m

from .osm import Bbox, Junction

CRITERIA = ("coverage", "view", "traffic", "connectivity", "neighbours", "data")


class Scoring(BaseModel):
    """configs/pilot_scoring.yaml"""

    model_config = ConfigDict(extra="forbid")

    weights: dict[str, float] = Field(
        default_factory=lambda: {
            "coverage": 0.30,
            "view": 0.15,
            "traffic": 0.15,
            "connectivity": 0.25,
            "neighbours": 0.10,
            "data": 0.05,
        }
    )
    own_radius_m: float = 60.0
    proxy_radius_m: float = 400.0
    # Connectivity: full at near_m from the current network, zero at far_m.
    near_m: float = 500.0
    far_m: float = 3000.0
    # A candidate within contiguous_m of the current network extends the corridor; further
    # away it belongs to a separate cluster.
    contiguous_m: float = 1500.0
    neighbour_radius_m: float = 600.0
    neighbour_cap: int = 8
    bus_stop_radius_m: float = 300.0
    bus_stop_cap: int = 6
    cluster_link_m: float = 700.0
    traffic_neutral: float = 0.5  # ASSUMPTION: no measurement = middle of the scale
    sensitivity_change: float = 0.5  # each weight x (1 +- this), renormalised
    top_n: int = 10

    def normalised(self) -> dict[str, float]:
        total = sum(self.weights[c] for c in CRITERIA)
        return {c: self.weights[c] / total for c in CRITERIA}


@dataclass(frozen=True)
class CameraFact:
    """What we know about one camera, all from committed or measured data."""

    id: str
    name: str
    lat: float
    lon: float
    availability: float  # 0..1: measured share of good visits (probe / fleet runs)
    availability_source: str
    view: float  # 0..1: 1 verified, 0.5 unverified usable, low for poor / not road-facing
    view_note: str
    vehicles: float | None  # mean vehicles per analysed picture, None = not measured
    mode: str  # stream / snapshot / disabled


@dataclass
class Candidate:
    junction: Junction
    distance_to_network_m: float
    nearest_light: str
    cameras: list[tuple[CameraFact, float]] = field(default_factory=list)  # (camera, metres)
    neighbours: int = 0
    bus_stops: int = 0
    parts: dict[str, float] = field(default_factory=dict)
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    cluster: str = ""
    best: tuple[CameraFact, float] | None = None  # the camera that gives the most coverage

    @property
    def contiguous(self) -> bool:
        return self.parts.get("_contiguous", 0.0) > 0


def linear(value: float, full_at: float, zero_at: float) -> float:
    """1 at or below full_at, 0 at or above zero_at, linear between."""
    if value <= full_at:
        return 1.0
    if value >= zero_at:
        return 0.0
    return (zero_at - value) / (zero_at - full_at)


def coverage_of(distance_m: float, s: Scoring) -> float:
    """1 for an own camera (<= 60 m), 0.6 just beyond, down to 0.2 at the proxy radius."""
    if distance_m <= s.own_radius_m:
        return 1.0
    if distance_m > s.proxy_radius_m:
        return 0.0
    return 0.2 + 0.4 * (s.proxy_radius_m - distance_m) / (s.proxy_radius_m - s.own_radius_m)


def build_candidates(
    junctions: list[Junction],
    lights: dict[str, tuple[float, float]],
    cameras: list[CameraFact],
    bus_stops: list[tuple[float, float]],
    scoring: Scoring,
    network_bbox: Bbox,
) -> list[Candidate]:
    """Every OSM junction that is not already in the current network (inside its bbox or
    within own_radius_m of one of its lights)."""
    out = []
    for j in junctions:
        dist, light = min((haversine_m(j.lat, j.lon, la, lo), i) for i, (la, lo) in lights.items())
        if network_bbox.contains(j.lat, j.lon) or dist <= scoring.own_radius_m:
            continue
        c = Candidate(j, round(dist), light)
        for cam in cameras:
            d = haversine_m(j.lat, j.lon, cam.lat, cam.lon)
            if d <= scoring.proxy_radius_m:
                c.cameras.append((cam, round(d)))
        c.cameras.sort(key=lambda x: (x[1], x[0].id))
        c.neighbours = sum(
            1
            for o in junctions
            if o is not j and haversine_m(j.lat, j.lon, o.lat, o.lon) <= scoring.neighbour_radius_m
        )
        c.bus_stops = sum(
            1
            for la, lo in bus_stops
            if haversine_m(j.lat, j.lon, la, lo) <= scoring.bus_stop_radius_m
        )
        out.append(c)
    return out


def score(candidates: list[Candidate], scoring: Scoring, weights: dict[str, float] | None = None):
    """Fills parts, score, reasons and flags. Ranked best first (ties by junction id)."""
    w = weights or scoring.normalised()
    measured = [
        cam.vehicles for c in candidates for cam, _ in c.cameras if cam.vehicles is not None
    ]
    top_traffic = max(measured, default=0.0) or 1.0
    for c in candidates:
        s = scoring
        cover = 1.0
        for cam, d in c.cameras:
            cover *= 1 - coverage_of(d, s) * cam.availability
        coverage = 1 - cover
        best = min(
            c.cameras,
            key=lambda x: (-coverage_of(x[1], s) * x[0].availability, x[1], x[0].id),
            default=None,
        )
        c.best = best
        view = max((cam.view for cam, d in c.cameras if d <= s.proxy_radius_m), default=0.0)
        traffic_values = [cam.vehicles for cam, _ in c.cameras if cam.vehicles is not None]
        traffic = (
            min(1.0, max(traffic_values) / top_traffic) if traffic_values else s.traffic_neutral
        )
        connectivity = linear(c.distance_to_network_m, s.near_m, s.far_m)
        neighbours = min(c.neighbours, s.neighbour_cap) / s.neighbour_cap
        data = 0.5 * min(c.bus_stops, s.bus_stop_cap) / s.bus_stop_cap + 0.5 * bool(c.cameras)
        c.parts = {
            "coverage": round(coverage, 3),
            "view": round(view, 3),
            "traffic": round(traffic, 3),
            "connectivity": round(connectivity, 3),
            "neighbours": round(neighbours, 3),
            "data": round(data, 3),
            "_contiguous": float(c.distance_to_network_m <= s.contiguous_m),
        }
        c.score = round(100 * sum(w[k] * c.parts[k] for k in CRITERIA), 1)
        c.reasons, c.flags = [], []
        if best:
            cam, d = best
            rel = "own" if d <= s.own_radius_m else "proxy"
            c.reasons.append(
                f"{rel} camera {cam.id} at {d} m (availability {cam.availability:.0%}, "
                f"{cam.availability_source})"
            )
            if rel == "proxy" or cam.view < 1:
                c.flags.append(f"check by eye: does {cam.id} show this junction? ({cam.view_note})")
        else:
            c.reasons.append("no IZUM camera within 400 m")
        if not traffic_values:
            c.flags.append("no measured traffic: neutral value used")
        c.reasons.append(
            f"{c.distance_to_network_m} m from the current network ({c.nearest_light})"
        )
        c.reasons.append(f"{c.neighbours} signalised junctions within {s.neighbour_radius_m:g} m")
        c.reasons.append(f"{c.bus_stops} bus stops within {s.bus_stop_radius_m:g} m")
        if len(c.junction.node_ids) > 4:
            c.flags.append(f"{len(c.junction.node_ids)} OSM signal nodes joined: check the extent")
    return sorted(candidates, key=lambda c: (-c.score, c.junction.id))


def sensitivity(candidates: list[Candidate], scoring: Scoring) -> dict:
    """Do the top candidates survive reasonable weight changes? Each weight is raised and
    lowered by `sensitivity_change` (the others renormalised), plus equal weights."""
    base = scoring.normalised()
    n = scoring.top_n
    top = [c.junction.id for c in score(list(candidates), scoring, base)[: min(5, n)]]
    scenarios = {}
    for k in CRITERIA:
        for sign, label in ((1, "+"), (-1, "-")):
            w = dict(base)
            w[k] = base[k] * (1 + sign * scoring.sensitivity_change)
            total = sum(w.values())
            scenarios[f"{k} {label}{scoring.sensitivity_change:.0%}"] = {
                x: v / total for x, v in w.items()
            }
    scenarios["equal weights"] = {k: 1 / len(CRITERIA) for k in CRITERIA}
    rows = {}
    survive: dict[str, int] = {cid: 0 for cid in top}
    for name, w in scenarios.items():
        ranked = [c.junction.id for c in score(list(candidates), scoring, w)]
        rows[name] = {
            "top5": ranked[:5],
            "rank_of_base_top": {cid: ranked.index(cid) + 1 for cid in top},
        }
        for cid in top:
            survive[cid] += ranked.index(cid) < n
    score(list(candidates), scoring, base)  # leave the candidates as the base ranking
    return {
        "base_top5": top,
        "scenarios": rows,
        "stays_in_top_n": {cid: f"{v}/{len(scenarios)}" for cid, v in survive.items()},
        "top_n": n,
    }


def clusters(candidates: list[Candidate], scoring: Scoring) -> dict[str, list[Candidate]]:
    """Separate clusters: candidates beyond contiguous_m, linked when closer than
    cluster_link_m (single linkage). Named after their best member."""
    far = [c for c in candidates if not c.contiguous]
    parent = list(range(len(far)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(far):
        for k in range(i):
            b = far[k]
            if (
                haversine_m(a.junction.lat, a.junction.lon, b.junction.lat, b.junction.lon)
                <= scoring.cluster_link_m
            ):
                parent[root(i)] = root(k)
    groups: dict[int, list[Candidate]] = {}
    for i, c in enumerate(far):
        groups.setdefault(root(i), []).append(c)
    out = {}
    for members in groups.values():
        members.sort(key=lambda c: (-c.score, c.junction.id))
        name = f"cluster_{members[0].junction.id}"
        for m in members:
            m.cluster = name
        out[name] = members
    return out


def cluster_score(members: list[Candidate], k: int = 3) -> float:
    """Mean of the best k members: a cluster needs several good junctions, not one."""
    best = sorted((m.score for m in members), reverse=True)[:k]
    return round(sum(best) / k, 1)


def bbox_of(points: list[tuple[float, float]], pad_m: float) -> Bbox:
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    return Bbox(min(lats), min(lons), max(lats), max(lons)).pad_m(pad_m).rounded()


def snake_id(text: str) -> str:
    """'Gazi Bulvarı × Fevzi Paşa' -> 'gazi_bulvari_x_fevzi_pasa' (intersections.yaml ids)."""
    table = str.maketrans("çğıöşüÇĞİÖŞÜâÂ", "cgiosuCGIOSUaA")
    out = []
    for ch in text.translate(table).lower().replace("×", " x "):
        out.append(ch if ch.isalnum() else "_")
    slug = "_".join(p for p in "".join(out).split("_") if p)
    slug = slug.replace("caddesi", "").replace("bulvari", "").replace("sokagi", "sk")
    slug = "_".join(p for p in slug.split("_") if p)[:47]
    return slug if slug and slug[0].isalpha() else f"j_{slug}"[:47]


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    return haversine_m(a[0], a[1], b[0], b[1])


def km(value_m: float) -> str:
    return f"{value_m / 1000:.1f} km" if value_m >= 1000 else f"{math.floor(value_m)} m"
