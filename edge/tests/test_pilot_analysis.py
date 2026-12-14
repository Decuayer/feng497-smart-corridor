"""Pilot expansion analysis: OSM junction join, scoring, sensitivity, clusters, ids.

A fixture only: no Overpass, no network. Deterministic: the same inputs give the same ranking.
"""

import json

import pytest

from corridor_edge import paths
from corridor_edge.pilot.analysis import (
    CRITERIA,
    CameraFact,
    Scoring,
    build_candidates,
    cluster_score,
    clusters,
    coverage_of,
    linear,
    score,
    sensitivity,
    snake_id,
)
from corridor_edge.pilot.osm import ATTRIBUTION, Bbox, junctions_from, road_stats


def signal(node_id, lat, lon, kind="traffic_signals"):
    return {"type": "node", "id": node_id, "lat": lat, "lon": lon, "tags": {"highway": kind}}


def road(way_id, nodes, kind, name):
    return {"type": "way", "id": way_id, "nodes": nodes, "tags": {"highway": kind, "name": name}}


# ~0.009 degrees of latitude = 1 km
OVERPASS = {
    "elements": [
        signal(10, 38.4300, 27.1400),
        signal(11, 38.4302, 27.1401),
        signal(20, 38.4400, 27.1400),
        signal(30, 38.4700, 27.2000),
        signal(31, 38.4730, 27.2000),
        signal(99, 38.4401, 27.1402, "bus_stop"),
        road(1, [10, 11], "primary", "Gazi Bulvarı"),
        road(2, [20], "secondary", "Şehitler Caddesi"),
    ]
}
LIGHTS = {"current_light": (38.4300, 27.1400)}
NETWORK = Bbox(38.425, 27.135, 38.435, 27.145)


def fact(cid, lat, lon, availability=1.0, view=0.5, vehicles=None):
    return CameraFact(
        cid, cid.upper(), lat, lon, availability, "test", view, "test", vehicles, "snapshot"
    )


def candidates(scoring=None, cams=None):
    junctions, stops = junctions_from(OVERPASS, 50)
    s = scoring or Scoring()
    cams = cams if cams is not None else [
        fact("near-20", 38.4401, 27.1401),  # own camera of junction 20
        fact("near-30", 38.4720, 27.2000, availability=0.3),  # proxy of 30 and 31
    ]  # fmt: skip
    built = build_candidates(junctions, LIGHTS, cams, stops, s, NETWORK)
    return score(built, s), s


def test_signal_nodes_are_joined_into_named_junctions():
    junctions, stops = junctions_from(OVERPASS, 50)
    assert [j.id for j in junctions] == ["osm_10", "osm_20", "osm_30", "osm_31"]
    j10 = junctions[0]
    assert j10.node_ids == [10, 11] and j10.name == "Gazi Bulvarı" and j10.major
    assert stops == [(38.4401, 27.1402)]
    assert junctions_from(OVERPASS, 500)[0][2].node_ids == [30, 31]  # wider join


def test_ranking_is_deterministic_and_skips_the_current_network():
    ranked, s = candidates()
    again, _ = candidates()
    assert [c.junction.id for c in ranked] == [c.junction.id for c in again]
    assert [c.score for c in ranked] == [c.score for c in again]
    assert "osm_10" not in [c.junction.id for c in ranked]  # inside the current network
    best = ranked[0]
    assert best.junction.id == "osm_20"  # own camera, close to the network, bus stop
    assert best.contiguous and best.parts["coverage"] == 1.0
    assert any("own camera near-20" in r for r in best.reasons)
    assert set(best.parts) >= set(CRITERIA)
    assert all(0 <= best.parts[k] <= 1 for k in CRITERIA)


def test_weights_change_the_score_as_documented():
    ranked, s = candidates()
    c = ranked[0]
    w = s.normalised()
    assert sum(w.values()) == pytest.approx(1)
    assert c.score == pytest.approx(100 * sum(w[k] * c.parts[k] for k in CRITERIA), abs=0.1)
    only_conn = Scoring(weights={k: (1.0 if k == "connectivity" else 0.0) for k in CRITERIA})
    ranked2, _ = candidates(only_conn)
    assert ranked2[0].junction.id == "osm_20"
    assert ranked2[-1].parts["connectivity"] == 0.0


def test_unmeasured_traffic_is_neutral_and_flagged():
    ranked, _ = candidates()
    assert all(c.parts["traffic"] == 0.5 for c in ranked)
    assert all(any("no measured traffic" in f for f in c.flags) for c in ranked)
    measured, _ = candidates(cams=[fact("near-20", 38.4401, 27.1401, vehicles=6.0)])
    assert measured[0].parts["traffic"] == 1.0


def test_sensitivity_and_separate_clusters():
    ranked, s = candidates()
    sens = sensitivity(ranked, s)
    assert len(sens["scenarios"]) == 2 * len(CRITERIA) + 1
    assert sens["base_top5"][0] == "osm_20"
    assert [c.junction.id for c in ranked][0] == "osm_20"  # the base ranking is restored
    groups = clusters(ranked, s)
    # Named after its best member: osm_31 is closer to the proxy camera.
    assert list(groups) == ["cluster_osm_31"]
    members = groups["cluster_osm_31"]
    assert [m.junction.id for m in members] == ["osm_31", "osm_30"]
    assert cluster_score(members) <= max(m.score for m in members)


def test_helpers():
    s = Scoring()
    assert coverage_of(10, s) == 1.0 and coverage_of(401, s) == 0.0
    assert 0.2 <= coverage_of(300, s) < 0.6
    assert linear(100, 500, 3000) == 1.0 and linear(1750, 500, 3000) == pytest.approx(0.5)
    assert snake_id("Gazi Bulvarı × Fevzi Paşa Caddesi") == "gazi_x_fevzi_pasa"
    assert snake_id("1203/4. Sokak").startswith("j_")
    line = [{"lat": 38.0, "lon": 27.0}, {"lat": 38.009, "lon": 27.0}]
    ways = {"elements": [{"type": "way", "tags": {"highway": "primary"}, "geometry": line}]}
    stats = road_stats(ways)
    assert stats["ways"] == 1 and stats["road_km"] == pytest.approx(1.0, abs=0.01)


def test_committed_outputs_carry_the_odbl_attribution_and_no_urls():
    out = paths.PILOT_REPORTS
    geo = json.loads((out / "candidates.geojson").read_text(encoding="utf-8"))
    assert geo["attribution"].startswith(ATTRIBUTION) and "ODbL" in geo["attribution"]
    assert "PROPOSAL" in geo["status"]
    junctions = json.loads(paths.OSM_JUNCTIONS.read_text(encoding="utf-8"))
    assert junctions["attribution"] == ATTRIBUTION
    for name in ("candidates.md", "sumo_extension.md", "README.md"):
        assert "OpenStreetMap" in (out / name).read_text(encoding="utf-8")
    proposal = (out / "intersections_proposal.yaml").read_text(encoding="utf-8")
    assert proposal.startswith("# DRAFT PROPOSAL, NOT APPLIED")
    text = (out / "candidates.csv").read_text(encoding="utf-8") + json.dumps(geo)
    assert "rtsp" not in text and "m3u8" not in text and "stream_url" not in text
