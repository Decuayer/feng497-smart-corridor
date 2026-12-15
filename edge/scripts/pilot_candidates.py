#!/usr/bin/env python3
"""Pilot expansion analysis: rank Izmir's signalised junctions as new pilot candidates.

    .venv/bin/python scripts/pilot_candidates.py            # everything, from the caches
    .venv/bin/python scripts/pilot_candidates.py --refresh  # ask Overpass again

A PROPOSAL for Demir, Öykü (SUMO), Ayça (baselines) and the AI: nothing here changes
simulation/, analysis/ or shared/contracts/intersections.yaml. Inputs:

* OpenStreetMap via Overpass (cached in data/raw/osm/, gitignored): signalised junctions, the
  roads through them, bus stops, and the roads inside each proposed SUMO box (ODbL);
* configs/cameras.yaml + camera_review.yaml, configs/fleet_plan.yaml;
* measured availability: committed probe summaries, plus local fleet run summaries
  (data/raw/edge_telemetry/fleet_*.json) when there are any;
* observed traffic: local live telemetry (data/raw/edge_telemetry/*.jsonl, live_izum only);
* the current network: shared/contracts/intersections.yaml (24 lights, pilot bbox).

Writes reports/pilot_candidates/: candidates.csv/.md, candidates.geojson, osm_junctions.geojson,
sumo_extension.md, intersections_proposal.yaml, and a copy of the GeoJSON for the dashboard
layer (dashboard/public/pilot_candidates.geojson). Deterministic for the same inputs.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from corridor_edge import paths  # noqa: E402
from corridor_edge.cameras.registry import load_registry  # noqa: E402
from corridor_edge.cameras.review import Reviews, apply_reviews  # noqa: E402
from corridor_edge.fleet.plan import load_plan, probe_evidence  # noqa: E402
from corridor_edge.pilot.analysis import (  # noqa: E402
    CRITERIA,
    CameraFact,
    Candidate,
    Scoring,
    bbox_of,
    build_candidates,
    cluster_score,
    clusters,
    score,
    sensitivity,
    snake_id,
)
from corridor_edge.pilot.osm import (  # noqa: E402
    ATTRIBUTION,
    Bbox,
    fetch,
    junctions_from,
    road_stats,
    roads_query,
    signals_query,
)

OUT = paths.PILOT_REPORTS
DASHBOARD = paths.REPO / "dashboard" / "public" / "pilot_candidates.geojson"
SCORING = paths.EDGE / "configs" / "pilot_scoring.yaml"
AREA = Bbox(38.30, 26.90, 38.56, 27.27)  # every IZUM camera with coordinates, padded
JOIN_M = 50.0  # OSM signal nodes closer than this are one junction
TOP_OPTIONS = 3
OPTION_HEADER = (
    "| List | Lead junction | Junctions | Mean score | Signals in box | OSM ways | Road km "
    "| Cameras | Bbox (S,W,N,E) |"
)


def camera_facts(registry, plan, evidence: dict[str, str]) -> list[CameraFact]:
    fleet = fleet_availability()
    vehicles = observed_vehicles()
    entries = plan.by_id() if plan else {}
    out = []
    for cam in registry.cameras:
        if cam.lat is None or cam.lon is None:
            continue
        measured = evidence.get(cam.id)
        if cam.id in fleet:
            availability, source = fleet[cam.id], "fleet runs"
        elif measured in ("ONLINE", "DEGRADED"):
            availability, source = 1.0, "1 probe round, 2026-12-11"
        elif measured is None and cam.has_stream:
            availability, source = 0.3, "probe inconclusive"  # ASSUMPTION: unknown = low
        else:
            availability, source = 0.0, f"probe: {measured or 'no stream'}"
        link = cam.intersection
        tags = set(cam.tags)
        if link and link.view_verified:
            view, note = 1.0, "view verified"
        elif "not_road_facing" in tags:
            view, note = 0.0, "not road-facing"
        elif tags & {"poor_view", "low_priority"}:
            view, note = 0.3, "poor view (review)"
        elif "poor_quality" in tags:
            view, note = 0.4, "poor picture quality"
        elif availability > 0:
            view, note = 0.5, "view not checked yet"
        else:
            view, note = 0.2, "no picture seen"
        mode = entries[cam.id].mode if cam.id in entries else "disabled"
        out.append(
            CameraFact(
                cam.id,
                cam.name,
                cam.lat,
                cam.lon,
                availability,
                source,
                view,
                note,
                vehicles.get(cam.id),
                mode,
            )
        )
    return out


def fleet_availability() -> dict[str, float]:
    """Share of successful visits per camera over the local fleet run summaries."""
    visits: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for path in sorted(paths.TELEMETRY.glob("fleet_*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("model", {}).get("name") == "stub":
            continue  # synthetic runs say nothing about the real cameras
        for cid, cam in data.get("fleet", {}).get("cameras", {}).items():
            visits[cid][0] += cam.get("successes", 0)
            visits[cid][1] += cam.get("visits", 0)
    return {cid: ok / total for cid, (ok, total) in visits.items() if total}


def observed_vehicles() -> dict[str, float]:
    """Mean vehicles per analysed picture of real IZUM pictures in the local telemetry."""
    sums: dict[str, list[float]] = defaultdict(lambda: [0.0, 0])
    for path in sorted(paths.TELEMETRY.glob("*.jsonl")):
        with path.open(encoding="utf-8") as f:
            for line in f:
                if '"camera_observation"' not in line or '"live_izum"' not in line:
                    continue
                msg = json.loads(line)
                if msg.get("synthetic"):
                    continue
                p = msg["payload"]
                total = sum(v for v in p["counts_by_class"].values() if v is not None)
                sums[p["camera_id"]][0] += total
                sums[p["camera_id"]][1] += 1
    return {cid: round(s / n, 2) for cid, (s, n) in sums.items() if n >= 20}


def network() -> tuple[dict[str, tuple[float, float]], dict[str, str], Bbox]:
    doc = yaml.safe_load(paths.INTERSECTIONS.read_text(encoding="utf-8"))
    lights = {
        x["id"]: (x["location"]["lat"], x["location"]["lon"])
        for x in doc["intersections"] + doc.get("network_lights", [])
    }
    names = {x["id"]: x.get("display_name", x["id"]) for x in doc["intersections"]}
    b = doc["pilot_area"]["bbox"]
    return lights, names, Bbox(b["lat_min"], b["lon_min"], b["lat_max"], b["lon_max"])


def feature(lon: float, lat: float, props: dict, geometry: dict | None = None) -> dict:
    return {
        "type": "Feature",
        "geometry": geometry or {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
        "properties": props,
    }


def polygon(b: Bbox) -> dict:
    ring = [
        [b.west, b.south],
        [b.east, b.south],
        [b.east, b.north],
        [b.west, b.north],
        [b.west, b.south],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def options(ranked: list[Candidate], groups: dict, junctions, lights, scoring) -> list[dict]:
    """Up to TOP_OPTIONS contiguous extensions (around the best contiguous candidates, one
    per nearest network light) and TOP_OPTIONS separate clusters, each with a SUMO box."""
    out = []
    seen_lights = set()
    for c in [x for x in ranked if x.contiguous]:
        if c.nearest_light in seen_lights:
            continue
        seen_lights.add(c.nearest_light)
        near = [
            x
            for x in ranked
            if x.contiguous
            and x.nearest_light == c.nearest_light
            or (
                x.contiguous
                and _dist(x, c) <= scoring.cluster_link_m
                and x.junction.id != c.junction.id
            )
        ]
        members = sorted({x.junction.id: x for x in [c, *near]}.values(), key=_rank)[:6]
        pts = [(m.junction.lat, m.junction.lon) for m in members] + [lights[c.nearest_light]]
        out.append(_option("contiguous", c, members, bbox_of(pts, 150), junctions))
        if len([o for o in out if o["kind"] == "contiguous"]) >= TOP_OPTIONS:
            break
    ranked_groups = sorted(groups.items(), key=lambda kv: (-cluster_score(kv[1]), kv[0]))
    for name, members in ranked_groups[:TOP_OPTIONS]:
        best = members[:6]
        pts = [(m.junction.lat, m.junction.lon) for m in best]
        option = _option("cluster", best[0], best, bbox_of(pts, 200), junctions)
        option["cluster"], option["cluster_score"] = name, cluster_score(members)
        out.append(option)
    return out


def _dist(a: Candidate, b: Candidate) -> float:
    from corridor_edge.cameras.geo import haversine_m

    return haversine_m(a.junction.lat, a.junction.lon, b.junction.lat, b.junction.lon)


def _rank(c: Candidate):
    return (-c.score, c.junction.id)


def _option(kind: str, lead: Candidate, members: list[Candidate], box: Bbox, junctions) -> dict:
    inside = [j for j in junctions if box.contains(j.lat, j.lon)]
    return {
        "kind": kind,
        "id": f"{kind}_{lead.junction.id}",
        "lead": lead.junction.id,
        "name": lead.junction.name,
        "members": [m.junction.id for m in members],
        "mean_score": round(sum(m.score for m in members) / len(members), 1),
        "bbox": box,
        "signals_in_bbox": [
            {"id": j.id, "name": j.name, "lat": j.lat, "lon": j.lon, "osm_nodes": j.node_ids}
            for j in inside
        ],
        "cameras": sorted({cam.id for m in members for cam, _ in m.cameras}),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--refresh", action="store_true", help="ask Overpass again (needs network)")
    args = ap.parse_args(argv)
    scoring = Scoring.model_validate(yaml.safe_load(SCORING.read_text(encoding="utf-8")) or {})
    registry = apply_reviews(load_registry(paths.REGISTRY), Reviews.load(paths.CAMERA_REVIEW))
    try:
        plan = load_plan(paths.FLEET_PLAN)
    except ValueError:  # the very first run: fleet-plan needs osm_junctions.geojson first
        plan = None
    evidence = probe_evidence(paths.PROBE_REPORTS)
    data = fetch(signals_query(AREA), paths.OSM_CACHE / "signals_izmir.json", args.refresh)
    junctions, stops = junctions_from(data, JOIN_M)
    lights, pilot_names, net_box = network()
    cameras = camera_facts(registry, plan, evidence)
    candidates = build_candidates(junctions, lights, cameras, stops, scoring, net_box)
    ranked = score(candidates, scoring)
    sens = sensitivity(ranked, scoring)
    groups = clusters(ranked, scoring)
    opts = options(ranked, groups, junctions, lights, scoring)
    current = fetch(
        roads_query(net_box), paths.OSM_CACHE / "roads_current_network.json", args.refresh
    )
    reference = road_stats(current)
    reference["signals"] = sum(1 for j in junctions if net_box.contains(j.lat, j.lon))
    for o in opts:
        b = o["bbox"]
        cache = paths.OSM_CACHE / f"roads_{o['id']}_{'_'.join(map(str, b.as_list()))}.json"
        o["size"] = road_stats(fetch(roads_query(b), cache, args.refresh))
    OUT.mkdir(parents=True, exist_ok=True)

    # ---- osm_junctions.geojson: every signalised junction of the camera area (ODbL) -----
    write_json(
        paths.OSM_JUNCTIONS,
        {
            "type": "FeatureCollection",
            "attribution": ATTRIBUTION,
            "osm_base": data.get("osm3s", {}).get("timestamp_osm_base"),
            "features": [
                feature(
                    j.lon,
                    j.lat,
                    {"id": j.id, "name": j.name, "osm_nodes": j.node_ids, "major": j.major},
                )
                for j in junctions
            ],
        },
    )

    # ---- candidates.csv ---------------------------------------------------------------
    header = ["rank", "junction_id", "name", "score", "list", "cluster", *CRITERIA]
    header += ["distance_to_network_m", "nearest_light", "cameras", "neighbours", "bus_stops"]
    header += ["lat", "lon", "osm_nodes", "reasons", "check_by_eye"]
    with (OUT / "candidates.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for rank, c in enumerate(ranked, 1):
            w.writerow(
                [
                    rank,
                    c.junction.id,
                    c.junction.name,
                    c.score,
                    "contiguous" if c.contiguous else "cluster",
                    c.cluster,
                    *(c.parts[k] for k in CRITERIA),
                    c.distance_to_network_m,
                    c.nearest_light,
                    " ".join(f"{cam.id}@{d}m" for cam, d in c.cameras),
                    c.neighbours,
                    c.bus_stops,
                    c.junction.lat,
                    c.junction.lon,
                    " ".join(map(str, c.junction.node_ids)),
                    "; ".join(c.reasons),
                    "; ".join(c.flags),
                ]
            )

    # ---- candidates.geojson (also the dashboard layer) ----------------------------------
    rank_of = {c.junction.id: i for i, c in enumerate(ranked, 1)}
    features = [
        feature(
            c.junction.lon,
            c.junction.lat,
            {
                "kind": "candidate",
                "id": c.junction.id,
                "name": c.junction.name,
                "rank": rank_of[c.junction.id],
                "score": c.score,
                "list": "contiguous" if c.contiguous else "cluster",
                "cluster": c.cluster or None,
                "parts": {k: c.parts[k] for k in CRITERIA},
                "cameras": [{"id": cam.id, "distance_m": d} for cam, d in c.cameras],
                "camera_coverage": c.parts["coverage"],
                "distance_to_network_m": c.distance_to_network_m,
                "reasons": c.reasons,
                "check_by_eye": c.flags,
            },
        )
        for c in ranked[:60]
    ]
    features += [
        feature(
            cam.lon,
            cam.lat,
            {
                "kind": "camera",
                "id": cam.id,
                "name": cam.name,
                "mode": cam.mode,
                "availability": round(cam.availability, 2),
                "view": cam.view_note,
            },
        )
        for cam in cameras
    ]
    features += [
        feature(
            0,
            0,
            {
                "kind": "extension_area",
                "id": o["id"],
                "list": o["kind"],
                "name": o["name"],
                "mean_score": o["mean_score"],
                "members": o["members"],
                "signals_in_bbox": len(o["signals_in_bbox"]),
                "road_km": o["size"]["road_km"],
            },
            polygon(o["bbox"]),
        )
        for o in opts
    ]
    geo = {
        "type": "FeatureCollection",
        "attribution": ATTRIBUTION + "; camera list: İzmir Büyükşehir Belediyesi, CC BY 4.0",
        "status": "PROPOSAL (edge/reports/pilot_candidates/README.md); not part of any contract",
        "weights": scoring.normalised(),
        "features": features,
    }
    write_json(OUT / "candidates.geojson", geo)
    write_json(DASHBOARD, geo)

    # ---- intersections_proposal.yaml (DRAFT, not applied) -------------------------------
    proposal_ids = []
    for o in opts:
        proposal_ids += o["members"][:3]
    proposal_ids = list(dict.fromkeys(proposal_ids))
    by_id = {c.junction.id: c for c in ranked}
    entries = []
    for jid in proposal_ids:
        c = by_id[jid]
        cam = c.best
        entries.append(
            {
                "id": snake_id(c.junction.name),
                "display_name": c.junction.name,
                "class": "pilot",
                "actuation": "sim_only",
                "location": {"lat": c.junction.lat, "lon": c.junction.lon},
                "sumo_tls_id": "TBD",
                "proposal": {
                    "osm_signal_nodes": c.junction.node_ids,
                    "score": c.score,
                    "list": "contiguous" if c.contiguous else "cluster",
                    "camera": cam and {"id": cam[0].id, "distance_m": cam[1]},
                    "needs_manual_verification": True,
                },
            }
        )
    text = (
        "# DRAFT PROPOSAL, NOT APPLIED. Generated by edge/scripts/pilot_candidates.py.\n"
        "# Possible new pilot entries for shared/contracts/intersections.yaml. Öykü owns that\n"
        "# file and the SUMO ids; nothing changes until every affected owner approves a PR.\n"
        "# Locations: centre of the joined OSM signal nodes (© OpenStreetMap contributors, "
        "ODbL).\n"
        + yaml.safe_dump({"proposed_intersections": entries}, allow_unicode=True, sort_keys=False)
    )
    (OUT / "intersections_proposal.yaml").write_text(text, encoding="utf-8")

    write_markdown(ranked, sens, opts, reference, scoring, cameras)
    print(f"{len(junctions)} OSM junctions, {len(candidates)} candidates, {len(opts)} options")
    for o in opts:
        print(f"  {o['kind']:10} {o['name'][:50]:50} {o['mean_score']:5} {o['size']['road_km']} km")
    return 0


def write_markdown(ranked, sens, opts, reference, scoring, cameras) -> None:
    w = scoring.normalised()
    contiguous = [c for c in ranked if c.contiguous]
    separate = [c for c in ranked if not c.contiguous]

    def table(rows: list[Candidate], n: int) -> str:
        lines = [
            "| # | Junction | Score | Camera (m) | Cov | View | Traffic | Conn | Neigh "
            "| Data | Dist. to network | Check by eye |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for i, c in enumerate(rows[:n], 1):
            cam = f"`{c.best[0].id}` ({c.best[1]})" if c.best else "–"
            p = c.parts
            lines.append(
                f"| {i} | {c.junction.name} (`{c.junction.id}`) | **{c.score}** | {cam} | "
                f"{p['coverage']:.2f} | {p['view']:.2f} | {p['traffic']:.2f} | "
                f"{p['connectivity']:.2f} | {p['neighbours']:.2f} | {p['data']:.2f} | "
                f"{c.distance_to_network_m} m ({c.nearest_light}) | "
                f"{'; '.join(c.flags) or '–'} |"
            )
        return "\n".join(lines)

    scen = "\n".join(
        f"| {name} | {', '.join(f'`{x}`' for x in row['top5'])} | "
        + ", ".join(f"{row['rank_of_base_top'][cid]}" for cid in sens["base_top5"])
        + " |"
        for name, row in sens["scenarios"].items()
    )
    survive = ", ".join(f"`{cid}` {v}" for cid, v in sens["stays_in_top_n"].items())
    opt_rows = "\n".join(
        f"| {o['kind']} | {o['name']} (`{o['lead']}`) | {len(o['members'])} | {o['mean_score']} "
        f"| {len(o['signals_in_bbox'])} | {o['size']['ways']} | {o['size']['road_km']} | "
        f"{', '.join(f'`{c}`' for c in o['cameras']) or '–'} | "
        f"`{','.join(map(str, o['bbox'].as_list()))}` |"
        for o in opts
    )
    weights = ", ".join(f"{k} {v:.0%}" for k, v in w.items())
    usable = sum(1 for c in cameras if c.availability > 0)
    (OUT / "candidates.md").write_text(
        f"""# Pilot candidates: ranked tables

Generated by `edge/scripts/pilot_candidates.py`. Do not edit; the decision memo is
[README.md](README.md). Full table with every candidate and its reasons:
[candidates.csv](candidates.csv). Map layer: [candidates.geojson](candidates.geojson).

- **Weights:** {weights} (configs/pilot_scoring.yaml).
- **Candidates:** {len(ranked)} signalised OSM junctions outside the current network
  ({len(contiguous)} within {scoring.contiguous_m:g} m of it, {len(separate)} further away).
- **Cameras used:** {len(cameras)} with coordinates, {usable} with a measured picture.
- **Cov** coverage x availability, **View** view quality, **Traffic** vehicles per picture
  (0.5 = not measured), **Conn** connectivity to the current network, **Neigh** signalised
  neighbours, **Data** bus stops and an IZUM camera. All in 0..1; score = 100 x weighted sum.

## Contiguous corridor extensions (≤ {scoring.contiguous_m:g} m from the current network)

{table(contiguous, 15)}

## Separate clusters (further away)

{table(separate, 15)}

## Extension options (SUMO boxes, see sumo_extension.md)

{OPTION_HEADER}
|---|---|---|---|---|---|---|---|---|
{opt_rows}

Current network for comparison (pilot bbox of intersections.yaml): {reference['ways']} OSM ways,
{reference['road_km']} km of road, {reference['signals']} signalised OSM junctions.

## Sensitivity check

Each weight raised and lowered by {scoring.sensitivity_change:.0%} (the others renormalised),
and equal weights. Columns: the top 5 of that scenario, then the rank of today's top 5
({', '.join(f'`{x}`' for x in sens['base_top5'])}) in it.

| Scenario | Top 5 | Ranks of the base top 5 |
|---|---|---|
{scen}

Stays in the top {sens['top_n']} across all {len(sens['scenarios'])} scenarios: {survive}.

---
{ATTRIBUTION}. Camera names and positions: İzmir Büyükşehir Belediyesi, Trafik Kameraları,
CC BY 4.0. Camera availability: committed probe summaries (one round on 2026-12-11 is a
snapshot, not an availability figure) and local fleet runs where they exist.
""",
        encoding="utf-8",
    )

    blocks = []
    for o in opts:
        b = o["bbox"]
        sig = "\n".join(
            f"| `{s['id']}` | {s['name']} | {s['lat']:.5f}, {s['lon']:.5f} | "
            f"{' '.join(map(str, s['osm_nodes']))} |"
            for s in o["signals_in_bbox"]
        )
        size = o["size"]
        by_class = ", ".join(f"{k} {v}" for k, v in size["km_by_class"].items())
        block = f"""### {o['kind']}: {o['name']} (`{o['id']}`)

- **Bbox (south, west, north, east):** `{b.south},{b.west},{b.north},{b.east}`
- **Size estimate:** {size['ways']} OSM ways, {size['road_km']} km of drivable road
  ({by_class}); {len(o['signals_in_bbox'])} signalised junctions. For scale, the current
  network's box holds {reference['ways']} ways and {reference['road_km']} km.
- **Cameras:** {', '.join(f'`{c}`' for c in o['cameras']) or 'none'}

```bash
# Öykü: OSM extract and SUMO network for this box (same options as osm_alsancak_v1)
curl -o ext.osm "https://overpass-api.de/api/map?bbox={b.west},{b.south},{b.east},{b.north}"
netconvert --osm-files ext.osm -o ext.net.xml --geometry.remove --ramps.guess \\
  --junctions.join --tls.guess-signals --tls.discard-simple --tls.join \\
  --keep-edges.by-vclass passenger --remove-edges.isolated
```

| OSM junction | Name | Position | OSM signal nodes |
|---|---|---|---|
{sig}
"""
        blocks.append(block)
    (OUT / "sumo_extension.md").write_text(
        "# SUMO extension inputs (proposal for Öykü)\n\n"
        "Generated by `edge/scripts/pilot_candidates.py`. One block per extension option of\n"
        "[README.md](README.md). The `netconvert` options are a starting point, ASSUMPTION:\n"
        "the same as for osm_alsancak_v1; Öykü decides. Contiguous options include the nearest\n"
        "current light, so the new box overlaps the current network and can be merged with it.\n\n"
        + "\n".join(blocks)
        + f"\n---\n{ATTRIBUTION}.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    sys.exit(main())
