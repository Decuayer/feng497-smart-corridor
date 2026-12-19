"""Numbers of results v2.0 from run rows (made-up rows, no SUMO)."""

import json

import pytest

from corridor_ai.reporting import results_v2_0 as R

SEEDS = tuple(range(1000, 1012))


def _ev(strategy, tag, seed, time_s):
    trips = {f"ev{i}": {"time_s": time_s + i + seed % 3, "arrived": True} for i in range(4)}
    return {"scenario": "pm", "strategy": strategy, "tag": tag, "seed": seed, "scale": 1.0,
            "ev": {"trips": trips}}  # fmt: skip


def test_a_failed_run_a_gap_or_a_foreign_seed_stops_the_build(tmp_path):
    f = tmp_path / "runs.jsonl"
    row = {"scenario": "pm", "strategy": "b0", "scale": 1.0}

    def write(rows):
        f.write_text("\n".join(json.dumps(r) for r in rows))

    full = [{**row, "seed": s} for s in SEEDS]
    write(full)
    assert len(R.load(f, SEEDS)["strategies"]) == 12
    for bad, why in (
        (full[:-1], "missing"),
        (full + [{**row, "seed": 2000}], "unregistered"),
        (full + [full[0]], "two results"),
        (full + [{**row, "seed": 1, "error": "boom"}], "boom"),
        ([{**r, "tag": "odd"} for r in full], "unknown tag"),
    ):
        write(bad)
        with pytest.raises(ValueError, match=why):
            R.load(f, SEEDS)


def test_emergency_share_of_the_ceiling():
    rows = [_ev("b0", "ev_none", s, 600) for s in SEEDS]
    rows += [_ev("b0", "ev_wave", s, 400 + s % 5) for s in SEEDS]
    rows += [_ev("b0", "ev_ceiling", s, 200) for s in SEEDS]
    rows += [_ev("b0", "ev_wave_yield", s, 300) for s in SEEDS]
    rows += [_ev("b0", "ev_ceiling_yield", s, 100) for s in SEEDS]
    e, y = R.emergency(rows)
    assert y["variant"] == "wave_yield"
    assert y["share_of_ceiling_pct"] == pytest.approx(60, abs=1)  # of its own, higher bound
    assert e["variant"] == "wave" and e["change"]["verdict"] == "better"
    assert e["change"]["pct"] == pytest.approx(-33, abs=1)
    assert e["share_of_ceiling_pct"] == pytest.approx(50, abs=1)
    assert e["target_met"] is False  # 33 % is below the 50 % of the proposal


@pytest.mark.parametrize(
    ("pct", "verdict", "want"),
    [(-40, "better", "met"), (-10, "better", "partial"), (-40, "no clear difference", "not_met"),
     (5, "worse", "not_met")],
)  # fmt: skip
def test_met_needs_the_target_and_a_clear_difference(pct, verdict, want):
    assert R.status({"pct": pct, "verdict": verdict}, -30.6) == want


def test_rows_of_other_owners_stay_pending():
    c = {"pct": -20.0, "pct_ci95": 2.0, "p_holm": 0.001, "n": 12, "verdict": "better"}
    tab = {"pm": {"s1": {k: {"vs": {"b0": c}} for k, *_ in R.TARGETS}}}
    card = R.scorecard(tab, "s1", "pm", 0, 99)
    assert [r["status"] for r in card] == ["partial", "partial", "met", "met", "pending", "pending"]
    assert all(r.get("owner") for r in card if r["status"] == "pending")
