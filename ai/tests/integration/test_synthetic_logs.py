"""TASK-303 synthetic logs: one short SUMO scenario with an incident and an EV (a few s)."""

from __future__ import annotations

import dataclasses

import pytest

from corridor_ai.common.contracts import validate
from corridor_ai.decision_support.briefing import template_briefing
from corridor_ai.decision_support.evaluate import score
from corridor_ai.decision_support.facts import build_facts
from corridor_ai.decision_support.grounding import validate as ground
from corridor_ai.decision_support.synthetic_logs import (
    SyntheticLogConfig,
    load_scenario,
    run_scenario,
)

pytestmark = pytest.mark.sumo


@pytest.mark.parametrize("kind_share", [1.0, 0.0], ids=["accident", "lane_closure"])
def test_scenario_logs_are_valid_and_ground_truth_is_reported(tmp_path, kind_share):
    cfg = dataclasses.replace(
        SyntheticLogConfig(), n_scenarios=1, duration_s=2400, incidents_min=1, incidents_max=1,
        accident_share=kind_share, incident_min_s=600, incident_max_s=600,
        incident_earliest_s=600, ev_max=1, sensor_fault_prob=1.0,
    )  # fmt: skip
    man = run_scenario(cfg, 0, tmp_path)
    assert man["safety_violations"] == 0 and man["drift_mismatches"] == 0
    events, man2 = load_scenario(tmp_path / "scenario_00")
    assert man2 == man and man["synthetic"] is True
    for e in events:
        validate("system_log_event", e)
        assert e["synthetic"] is True
    inc = man["incidents"][0]
    assert inc["status"] == "ended" and inc["kind"] == (
        "accident" if kind_share else "lane_closure"
    )
    want = "accident_detected" if kind_share else "lane_blocked"
    det = [e for e in events if e["event_type"] == want]
    assert len(det) == 1 and det[0]["intersection_id"] == inc["intersection_id"]
    assert det[0]["correlation_id"] == inc["incident_id"]
    assert any(e["event_type"] == "lane_cleared" for e in events)
    assert man["sensor_faults"] and any(e["event_type"] == "sensor_offline" for e in events)
    sheet = build_facts(events, (man["start"], man["end"]))
    b = template_briefing(sheet)
    assert ground(b, sheet).ok
    s = score(sheet, b, man)
    assert s["incidents_reported"] == s["kind_correct"] == 1 and s["false_incident_alerts"] == 0
