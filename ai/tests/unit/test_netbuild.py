"""osm_alsancak_v1 build helpers (pure Python; the v1 network is read with sumolib)."""

import pytest

from corridor_ai.common.config import SignalLimits
from corridor_ai.common.registry import load_fixture
from corridor_ai.netbuild.checks import check_net
from corridor_ai.netbuild.tls_plans import (
    build_plan,
    equal_split,
    green_links,
    near_duplicates,
    plan_issues,
)

LIM = SignalLimits()


def test_green_links_and_near_duplicates():
    assert green_links("GgrrY") == frozenset({0, 1})
    # state 1 serves a subset of state 0 minus one link: near-duplicate of 0
    assert near_duplicates(["GGGr", "GGrr", "rrrG"], max_links=1) == [(1, 0)]
    assert near_duplicates(["GGGr", "Grrr", "rrrG"], max_links=1) == []


def test_build_plan_full_transitions_and_clamping():
    prog = [("GGrr", 5), ("yyrr", 3), ("rrGG", 120), ("rryy", 3)]
    plan = build_plan(prog, LIM, near_dup_max=2)
    assert plan.greens == ("GGrr", "rrGG")
    assert plan.green_s == (LIM.min_green_s, LIM.max_green_s)
    phases = plan.phases(LIM)
    assert [d for _, d in phases] == [10, 3, 1, 60, 3, 1]
    assert phases[1][0] == "yyrr" and phases[2][0] == "rrrr"
    assert plan_issues(phases, LIM) == []


def test_plan_issues_detects_violations():
    bad = [("GGrr", 5), ("yyrr", 4), ("rrGG", 30), ("rryy", 3)]
    issues = plan_issues(bad, LIM)
    assert any("lasts 5 s" in i for i in issues)
    assert any("yellow yyrr lasts 4 s" in i for i in issues)
    assert any("not followed by 1 s all-red" in i for i in issues)


def test_equal_split_respects_bounds():
    assert equal_split(2, 90, LIM) == 41
    assert equal_split(10, 90, LIM) == LIM.min_green_s
    assert equal_split(1, 200, LIM) == LIM.max_green_s


@pytest.fixture(scope="module")
def v1_checks():
    return check_net(load_fixture("osm_alsancak_v1").net, LIM)


def test_v1_every_light_passes_signal_checks(v1_checks):
    assert len(v1_checks) == 24
    bad = {t: c for t, c in v1_checks.items() if not c.ok}
    assert bad == {}


def test_v1_pilots_are_single_joined_controllers(v1_checks):
    fx = load_fixture("osm_alsancak_v1")
    for cid, tls in fx.agents.items():
        assert cid == tls
        assert len(v1_checks[tls].nodes) == 1, (cid, v1_checks[tls].nodes)
