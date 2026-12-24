"""The registered job list of the final evaluation (no SUMO)."""

import pytest

from corridor_ai.congestion import final as F
from corridor_ai.congestion.evaluate import TEST_SEEDS, portfolio
from corridor_ai.reporting.results_v2_0 import group_of

BLOCK = {"package": "s1_acyclic", "strategies": ["b0", "b1", "s1_acyclic"],
         "ablations": ["s1_acyclic+guard"], "measures": ["street_package"]}  # fmt: skip


def _jobs():
    return F.jobs({**portfolio(), "final": BLOCK})


def test_every_run_is_unique_and_covers_all_held_out_seeds():
    seen = {}
    for sc, st, seed, scale, p in _jobs():
        seen.setdefault((sc, st, (p or {}).get("tag", ""), scale), []).append(seed)
    assert all(tuple(v) == tuple(TEST_SEEDS) for v in seen.values())


def test_the_report_knows_every_tag_and_every_case_has_its_baseline():
    keys = {(sc, st, (p or {}).get("tag", "")) for sc, st, _, _, p in _jobs()}
    groups = {group_of({"tag": t}) for _, _, t in keys}
    assert groups == {"strategies", "measures", "robustness", "emergency"}
    for sc, _, tag in keys:
        if tag.startswith("rob_demand"):
            assert {(sc, b, tag) for b in ("b0", "b1")} <= keys
        else:
            assert {(sc, b, "") for b in ("b0", "b1")} <= keys


def test_the_package_must_be_evaluated_as_a_strategy():
    with pytest.raises(ValueError, match="must be one of"):
        F.jobs({**portfolio(), "final": {**BLOCK, "package": "s3"}})


def test_held_out_seeds_stay_closed_until_the_plan_is_registered(monkeypatch, tmp_path):
    assert F.registered("# Plan\n\nStatus: **REGISTERED** on x")
    assert not F.registered("Status: **DRAFT**. The plan is registered by the line REGISTERED.")
    plan = tmp_path / "plan.md"
    plan.write_text("Status: **DRAFT**.")
    monkeypatch.setattr(F, "PLAN", plan)
    monkeypatch.setattr(F, "portfolio", lambda: {**portfolio(), "final": BLOCK})
    monkeypatch.setattr(F, "run_batch", lambda *a: pytest.fail("a run was started"))
    with pytest.raises(SystemExit):
        F.main(["--out", str(tmp_path)])


def test_the_registered_block_is_complete():
    """The package is a tested strategy and every learned label has its three training seeds."""
    cfg = portfolio()
    todo = F.jobs(cfg)
    policies = cfg["policies"]
    bases = {st.split("@")[0].split("+")[0] for _, st, *_ in todo}
    assert {"b0", "b1", cfg["final"]["package"]} <= bases
    assert all(len(policies[b]["checkpoints"]) == 3 for b in bases if b in policies)
    assert not [b for b in bases if b.startswith("s2") or b.startswith("s3") if b not in policies]


def test_another_twin_brings_its_own_plan_seeds_and_scenarios():
    cfg = {
        "green_wave": {k: {} for k in ("wave", "ceiling", "ceiling_yield")},
        "test_seeds": [1100, 1101],
        "final": {"package": "s1_fair", "strategies": ["b0", "s1_fair"], "ablations": [],
                  "measures": [], "scenarios": ["pm_peak_100"], "ev_scenarios": ["pm_peak_100"],
                  "ev_variants": ["wave"], "demand": [1.1], "plan": "docs/x.md"},
    }  # fmt: skip
    todo = F.jobs(cfg)
    assert {j[2] for j in todo} == {1100, 1101}
    assert {j[0] for j in todo} == {"pm_peak_100"}
    assert F.plan_path(cfg).name == "x.md"


def test_a_second_evaluation_has_its_own_seeds_and_primary_scenario():
    block = {**BLOCK, "seeds": [1100, 1101], "primary": ["am_peak_100", "pm_normal"],
             "scenarios": ["am_peak_100", "pm_normal"]}  # fmt: skip
    todo = F.jobs({**portfolio(), "final": block})
    assert {s for _, _, s, _, _ in todo} == {1100, 1101}
    faults = {sc for sc, _, _, _, p in todo if (p or {}).get("tag", "").startswith("rob_")}
    assert faults == {"am_peak_100"}
