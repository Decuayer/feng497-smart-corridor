"""End-to-end demo with short horizons, template provider, no DQN, no forecast (~15 s)."""

from __future__ import annotations

import pytest

from corridor_ai.demo import DemoConfig, run

pytestmark = pytest.mark.sumo


def test_demo_runs_end_to_end(tmp_path):
    dc = DemoConfig(signal_horizon_s=300, ev_horizon_s=1800, ev_count=2, dqn=None,
                    provider="template", forecast="skip")  # fmt: skip
    res = run(dc, tmp_path, jobs=4)
    assert {"fixed_time", "webster"} <= set(res["signal"])  # + best-s Webster if swept
    for m in res["signal"].values():
        assert m["safety_violations"] == 0 and m["drift_mismatches"] == 0
    pair = res["ev"]["fixed_time"]
    assert pair["pre"]["ev_arrived"] == pair["base"]["ev_arrived"] == 2
    assert pair["pre"]["preemptions"] > 0 and pair["base"]["preemptions"] == 0
    assert res["briefing"]["ungrounded"] == 0 and res["briefing"]["provider"] == "template"
    text = (tmp_path / "demo.md").read_text("utf-8")
    assert "not the real digital twin" in text and "Operator briefing" in text
