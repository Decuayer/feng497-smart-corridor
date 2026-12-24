"""Results v3.0: the price of a green wave, and the committed report against its own numbers."""

import json

from corridor_ai.common.paths import AI_DIR
from corridor_ai.reporting import results_v3_0 as V3


def _row(tag, seed, delay):
    return {"scenario": "am", "strategy": "b0", "tag": tag, "seed": seed, "delay": delay}


def test_price_compares_with_the_same_route_without_a_wave():
    class Metric:
        @staticmethod
        def get(r):
            return r["delay"]

    rows = [
        _row(tag, seed, delay + seed)
        for seed in (1, 2, 3)
        for tag, delay in (
            ("ev_none", 100.0),
            ("ev_none_fast", 200.0),
            ("ev_wave", 110.0),
            ("ev_tuned_fast", 220.0),
            ("ev_ceiling", 5.0),
        )
    ]
    price = V3.ambulance_price(rows, Metric)
    assert set(price) == {("am", "b0", "wave"), ("am", "b0", "tuned_fast")}
    assert round(price["am", "b0", "wave"]["diff"], 6) == 10  # against none
    assert round(price["am", "b0", "tuned_fast"]["diff"], 6) == 20  # against none_fast


def test_committed_report_comes_from_the_committed_numbers():
    out = AI_DIR / "reports" / "results_v3.0"
    res = json.loads((out / "results.json").read_text("utf-8"))
    assert res["meta"]["runs"] == 972 and res["safety_violations"] == 0
    assert res["meta"]["primary"] == ["am_peak_100", "pm_normal"]
    notes = (out / "NOTES.md").read_text("utf-8")
    assert V3.report(res, notes) == (out / "REPORT.md").read_text("utf-8")
