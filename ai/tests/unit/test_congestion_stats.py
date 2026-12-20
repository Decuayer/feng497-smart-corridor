"""Paired statistics of the congestion study (no SUMO)."""

import math

import numpy as np
import pytest
from scipy import stats

from corridor_ai.congestion import stats as S


def test_paired_comparison_matches_scipy_and_uses_common_seeds_only():
    rng = np.random.default_rng(1)
    base = {s: 100 + 10 * rng.random() for s in range(12)}
    new = {s: v - 8 + rng.random() for s, v in base.items()}
    c = S.paired(base | {99: 1e9}, new)  # seed 99 has no partner
    a, b = [base[s] for s in range(12)], [new[s] for s in range(12)]
    assert c["n"] == 12
    assert c["p"] == pytest.approx(stats.ttest_rel(b, a).pvalue)
    lo, hi = stats.ttest_rel(b, a).confidence_interval(0.95)
    assert (c["diff"] - c["ci95"], c["diff"] + c["ci95"]) == pytest.approx((lo, hi))
    assert c["pct"] == pytest.approx(100 * c["diff"] / np.mean(a))
    assert c["effect_dz"] < 0


def test_sign_flip_test_is_exact():
    assert S.sign_flip_p(np.ones(12)) == pytest.approx(2 / 2**12)  # its floor with 12 seeds
    d = np.array([3.0, -1.0, 2.0])  # |sums| of the 8 sign patterns: 6 4 2 0, each twice
    assert S.sign_flip_p(d) == pytest.approx(4 / 8)


def test_holm_is_the_textbook_procedure():
    got = S.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": 0.005})
    assert got == pytest.approx({"d": 0.02, "a": 0.03, "c": 0.06, "b": 0.06})


def test_the_verdict_needs_enough_seeds_and_a_corrected_p_value():
    c = {"n": 12, "diff": -5.0, "p": 0.01, "p_holm": 0.01}
    assert S.verdict(c, "less") == "better"
    assert S.verdict(c, "more") == "worse"
    assert S.verdict({**c, "p_holm": 0.2}, "less") == "no clear difference"
    assert S.verdict({**c, "n": 3}, "less") == "too few runs"


def _row(strategy, seed, delay, scenario="pm"):
    return {"scenario": scenario, "strategy": strategy, "seed": seed, "total_delay_veh_h": delay}


def test_compare_corrects_over_strategies_and_scenarios_per_baseline():
    rows = [_row(s, k, d + k % 3 + (k * 7 % 5) / 10 * (s != "b0"), sc)
            for sc in ("am", "pm") for s, d in (("b0", 100), ("b1", 90), ("x", 80))
            for k in range(12)]  # fmt: skip
    out = S.compare(rows, S.metrics(2150)["delay"])
    assert set(out) == {"b0", "b1"} and set(out["b0"]["pm"]) == {"b1", "x"}
    assert set(out["b1"]["am"]) == {"b0", "x"}
    assert out["b0"]["pm"]["x"]["verdict"] == "better"
    assert out["b1"]["pm"]["b0"]["verdict"] == "worse"
    assert all(c["p_holm"] >= c["p"] for t in out.values() for s in t.values() for c in s.values())
    with pytest.raises(ValueError, match="two results"):
        S.compare(rows + [rows[0]], S.metrics(2150)["delay"])


def test_congestion_metrics_of_one_run():
    mfd = [[1800 + 60 * i, n, 0, 0] for i, n in enumerate([2000] + [2200] * 70 + [1900] * 19)]
    r = {"mfd": mfd, "throughput_veh_h": 1000, "left_in_network": 300, "never_entered": 30,
         "total_delay_veh_h": 10}  # fmt: skip
    m = S.metrics(2150)
    assert m["above_critical"].get(r) == 70
    assert m["recovery"].get(r) == pytest.approx((1800 + 60 * 70 - 5400) / 60)
    served = 1000 * 89 / 60
    assert m["delay_per_vehicle"].get(r) == pytest.approx(36000 / (served + 330))
    assert S.recovery_min({"mfd": [[6000, 100]]}, 2150, 5400) == 0
    assert math.isnan(S.mean_ci([1.0])["ci95"])


def test_a_zero_baseline_has_a_difference_but_no_percentage():
    c = S.paired({s: 0.0 for s in range(12)}, {s: 1.0 + s % 2 for s in range(12)})
    assert c["diff"] == pytest.approx(1.5) and c["pct"] is None and c["pct_ci95"] is None
    assert S.verdict({**c, "p_holm": c["p"]}, "less") == "worse"
