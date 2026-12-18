"""Fleet plan and scheduler: tiers, modes, intervals, fairness. No network."""

from collections import Counter

import pytest
from typer.testing import CliRunner

from corridor_edge import paths
from corridor_edge.cameras.models import Camera, IntersectionLink, Registry
from corridor_edge.cli import app
from corridor_edge.fleet.models import FleetSettings
from corridor_edge.fleet.plan import (
    build_plan,
    capacity,
    intervals,
    load_plan,
    probe_evidence,
    stream_groups,
)
from corridor_edge.fleet.scheduler import Rotation
from corridor_edge.fleet.sources import check_budget
from corridor_edge.ingest.config import LiveSettings


def cam(cid, lat=38.40, lon=27.10, **kw) -> Camera:
    base = dict(
        id=cid,
        name=cid.upper(),
        lat=lat,
        lon=lon,
        has_stream=True,
        manual_status="opened",
        manual_note=None,
        checked_at=None,
        tags=[],
        intersection=None,
        enabled=True,
    )
    return Camera(**(base | kw))


LINK = IntersectionLink(id="alsancak_station", relation="own", distance_m=12, name_match=False)


def fixture_registry() -> Registry:
    return Registry(
        cameras=[
            cam("tekel-meydani", 38.4364, 27.1470, intersection=LINK),
            cam("near-signal", 38.40, 27.10),
            cam("far-away", 38.50, 27.25),
            cam("silent", 38.40, 27.101),
            cam("switched-off", 38.40, 27.102),
            cam("no-url", 38.40, 27.103, has_stream=False, enabled=False),
            cam("pair-a", 38.40, 27.104, shares_stream_with=["pair-b"]),
            cam("pair-b", 38.40, 27.104, shares_stream_with=["pair-a"], intersection=LINK),
        ]
    )


EVIDENCE = {
    "tekel-meydani": "ONLINE",
    "near-signal": "ONLINE",
    "far-away": "ONLINE",
    "silent": "TIMEOUT",
    "switched-off": "NO_FRAMES (channel_disabled)",
    "pair-a": "ONLINE",
}


def plan(budget=1, **settings):
    return build_plan(
        fixture_registry(),
        FleetSettings(**settings),
        budget,
        pilots=[(38.4364, 27.1470)],
        junctions=[(38.4001, 27.1001)],
        evidence=EVIDENCE,
    )


def test_modes_tiers_and_probation():
    p = plan().by_id()
    assert p["tekel-meydani"].mode == "stream" and p["tekel-meydani"].tier == 1
    assert p["near-signal"].tier == 2 and p["far-away"].tier == 3
    assert p["silent"].probation and p["silent"].expected_interval_s == 86400
    assert p["switched-off"].mode == "disabled" and "once a day" in p["switched-off"].reason
    assert p["no-url"].mode == "disabled" and p["no-url"].reason == "no stream URL"
    # A shared stream is one visit, as important as its most important camera.
    assert p["pair-a"].camera_ids == ["pair-a", "pair-b"] == p["pair-b"].camera_ids
    assert p["pair-a"].expected_interval_s == p["pair-b"].expected_interval_s


def test_plan_is_deterministic_and_respects_the_minute_floor():
    assert plan() == plan()
    for e in plan(budget=3).entries:
        if e.mode == "snapshot" and not e.probation:
            assert e.expected_interval_s >= 60


def test_higher_tiers_are_refreshed_more_often():
    p = plan(visit_cost_s=200).by_id()  # a slow server: nobody reaches the 60 s floor
    assert p["pair-a"].expected_interval_s < p["near-signal"].expected_interval_s
    assert p["near-signal"].expected_interval_s < p["far-away"].expected_interval_s


def test_shared_slot_with_budget_one_and_dedicated_slot_above():
    s = FleetSettings()
    rate, stream = capacity(s, budget=1, streams=1)
    assert rate == pytest.approx(0.5 / s.visit_cost_s) and stream == s.stream_share.yield_s + 15
    rate, stream = capacity(s, budget=2, streams=1)
    assert rate == pytest.approx(1 / s.visit_cost_s) and stream == 0.5


def test_water_filling_caps_at_the_floor_and_shares_the_rest():
    out = intervals({"a": 3, "b": 1}, rate=0.03, floor=60)
    assert out["a"] == 60  # would be 44 s: capped
    assert out["b"] == pytest.approx(1 / (0.03 - 1 / 60), abs=0.1)  # gets the rest
    assert intervals({"a": 1}, rate=0.0, floor=60) == {"a": 86400.0}


def test_stream_groups():
    groups = stream_groups(fixture_registry().cameras)
    assert groups["pair-a"] == ["pair-a", "pair-b"] and "pair-b" not in groups
    assert "no-url" not in groups


def test_committed_plan_is_up_to_date():
    result = CliRunner().invoke(app, ["fleet-plan", "--check"])
    assert result.exit_code == 0, result.output
    loaded = load_plan(paths.FLEET_PLAN)
    # The committed budget follows configs/live.yaml and must be proven by the newest ramp test.
    budget = LiveSettings.load(paths.LIVE_CONFIG).gate.max_connections
    assert loaded.budget == budget
    check_budget(budget, paths.PROBE_REPORTS)  # raises if the ramp test does not allow it
    assert {e.id for e in loaded.entries if e.mode == "stream"} == {"tekel-meydani"}


def test_probe_evidence_reads_the_latest_summary():
    evidence = probe_evidence(paths.PROBE_REPORTS)
    assert evidence["tekel-meydani"] == "ONLINE"
    assert evidence["guzelyali"] == "NO_FRAMES (channel_disabled)"


# ---- scheduler -----------------------------------------------------------------------------
def run_rotation(rotation: Rotation, seconds: float, step: float = 10.0, fail=()) -> Counter:
    visits: Counter = Counter()
    t = 0.0
    while t < seconds:
        cid = rotation.pick(t)
        if cid:
            visits[cid] += 1
            rotation.done(cid, t + 3, ok=cid not in fail, wait_s=60 if cid in fail else 0)
        t += step
    return visits


def test_rotation_is_fair_and_priority_weighted():
    weights = {f"t1-{i}": 3.0 for i in range(5)} | {f"t3-{i}": 1.0 for i in range(15)}
    rotation = Rotation(weights, min_interval_s=60, reprobe_every_s=86400)
    visits = run_rotation(rotation, seconds=24 * 3600)
    t1 = [visits[k] for k in weights if k.startswith("t1")]
    t3 = [visits[k] for k in weights if k.startswith("t3")]
    assert max(t1) - min(t1) <= 1 and max(t3) - min(t3) <= 1  # fair inside a tier
    assert sum(t1) / len(t1) == pytest.approx(3 * sum(t3) / len(t3), rel=0.05)  # weighted
    assert all(v > 0 for v in visits.values())  # nobody starves


def test_rotation_never_visits_a_camera_more_often_than_the_floor():
    rotation = Rotation({"a": 3.0, "b": 1.0}, min_interval_s=60, reprobe_every_s=86400)
    times: dict[str, list[float]] = {"a": [], "b": []}
    t = 0.0
    while t < 3600:
        if cid := rotation.pick(t):
            times[cid].append(t)
            rotation.done(cid, t + 1, ok=True)
        t += 1
    for seen in times.values():
        assert all(b - a >= 60 for a, b in zip(seen, seen[1:], strict=False))
    assert rotation.slots["a"].achieved_interval_s == pytest.approx(60, abs=2)


def test_probation_is_asked_once_a_day_until_it_answers():
    rotation = Rotation({"good": 1.0, "silent": 1.0}, 60, 86400, probation={"silent"})
    visits = run_rotation(rotation, seconds=3 * 3600, fail={"silent"})
    assert visits["silent"] == 1 and visits["good"] > 100
    rotation = Rotation({"good": 1.0, "back": 3.0}, 60, 86400, probation={"back"})
    first = rotation.pick(0.0)
    assert first == "good"  # known-good cameras come first
    assert rotation.pick(0.0) == "back"
    rotation.done("back", 1.0, ok=True)
    assert not rotation.slots["back"].probation and rotation.slots["back"].weight == 3.0


def test_backoff_and_hold_delay_the_next_visit():
    rotation = Rotation({"a": 1.0}, 60, 86400)
    assert rotation.pick(0) == "a"
    rotation.done("a", 5, ok=False, wait_s=300)
    assert rotation.pick(100) is None and rotation.next_due_in(100) == pytest.approx(205)
    rotation.hold("a", float("inf"))
    assert rotation.pick(10**9) is None
