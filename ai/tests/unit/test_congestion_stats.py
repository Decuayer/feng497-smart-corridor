import math

import pytest

from corridor_ai.congestion import stats as S


def test_paired_difference_and_interval():
    p = S.paired({1: 100.0, 2: 110.0, 3: 90.0}, {1: 90.0, 2: 98.0, 3: 82.0})
    assert p.diff == pytest.approx(-10) and p.diff_pct == pytest.approx(-10)
    assert p.ci_low < -10 < p.ci_high < 0
    assert p.effect_dz == pytest.approx(-5)


def test_missing_pairs_are_an_error():
    with pytest.raises(ValueError, match="unpaired"):
        S.paired({1: 1.0, 2: 1.0}, {1: 1.0})


def test_sign_flip_is_exact_for_small_samples():
    assert S.sign_flip_p([1.0] * 10) == pytest.approx(2 / 2**10)
    assert S.sign_flip_p([0.0, 0.0]) == 1.0
    assert S.sign_flip_p([1.0, -1.0, 1.0, -1.0]) == 1.0


def test_holm_is_monotone_and_keeps_the_order_given():
    assert S.holm([0.04, 0.01, 0.03]) == pytest.approx([0.06, 0.03, 0.06])
    assert S.holm([0.9, 0.8]) == [1.0, 1.0]


def test_compare_corrects_over_the_whole_family():
    rows = []
    for seed in range(10):
        for st, v in (("b0", 100 + seed), ("good", 80 + seed), ("same", 100 + seed)):
            rows.append({"scenario": "pm", "strategy": st, "seed": seed, "x": {"d": v}})
    res = {r["strategy"]: r for r in S.compare(rows, ["pm"], ["b0", "good", "same"], ["b0"], "x.d")}
    assert res["good"]["significant"] and res["good"]["p_holm"] == pytest.approx(4 / 1024)
    assert not res["same"]["significant"]


def test_failed_and_duplicate_runs_stop_the_report():
    r = {"scenario": "pm", "strategy": "b0", "seed": 1, "x": 1.0}
    with pytest.raises(ValueError, match="duplicate"):
        S.by_seed([r, r], "pm", "b0", "x")
    with pytest.raises(ValueError, match="failed"):
        S.by_seed([r | {"error": "boom"}], "pm", "b0", "x")
    assert math.isnan(S.value({"a": None}, "a"))
