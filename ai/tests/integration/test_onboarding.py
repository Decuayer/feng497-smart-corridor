"""Onboarding kit end to end on the toy network (random-trip demand, short smoke runs)."""

from __future__ import annotations

import pytest

from corridor_ai.common.registry import load_fixture
from corridor_ai.onboarding import run

pytestmark = pytest.mark.sumo


def test_onboarding_end_to_end_on_toy_network(tmp_path):
    toy = load_fixture("toy_corridor")
    rep, text = run("toy_onboard", toy.net, dict(toy.agents), list(toy.agents), smoke_s=600,
                    out_dir=tmp_path / "out", fixture_dir=tmp_path / "fx")  # fmt: skip
    assert not rep.failed, [c for c in rep.checks if c.status == "FAIL"]
    names = {c.name: c.status for c in rep.checks}
    assert names["fixed-time 600 s: 0 drift"] == "PASS"
    assert names["MARL env, random legal actions: 0 drift / 0 violations / 0 illegal"] == "PASS"
    assert names["demand"] == "WARN"  # placeholder random trips
    assert (tmp_path / "fx" / "random.trips.xml").exists()
    assert (tmp_path / "out" / "report.md").read_text("utf-8") == text and "READY" in text
