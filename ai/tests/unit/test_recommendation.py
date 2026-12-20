"""Number blocks of the recommendation, from made-up results."""

import pytest

from corridor_ai.reporting import recommendation as R


def _c(pct, half=2.0, verdict="better"):
    return {"pct": pct, "pct_ci95": half, "diff": 10 * pct, "ci95": 10 * half, "verdict": verdict}


def _results():
    def strat(d):
        m = {k: {"vs": {"b0": _c(d)}} for k in ("delay", "co2", "fuel", "bus")}
        return {**m, "side_street": {"vs": {"b0": _c(40.0, 5.0, "worse")}}}

    return {
        "meta": {"package": "s1_acyclic"},
        "strategies": {s: {"b1": strat(-20), "s1_acyclic": strat(-27)} for s in R.PEAKS},
        "measures": {s: {"s1_acyclic|street_package": strat(-33)} for s in R.PEAKS},
        "detail": {s: {"b0": {"vehicle_km": 1e5}} for s in R.PEAKS},
    }


def test_blocks_are_replaced_and_the_text_around_them_stays():
    text = "before\n<!-- auto:steps -->\nold 99 %\n<!-- /auto -->\nafter"
    once = R.fill(text, _results(), "en")
    assert once.startswith("before\n") and once.endswith("\nafter") and "old 99 %" not in once
    assert "−27.0 % (−29.0 … −25.0), clear" in once
    assert R.fill(once, _results(), "en") == once  # a second run changes nothing


@pytest.mark.parametrize("lang", ["en", "tr"])
def test_the_price_is_in_the_appraisal(lang):
    table = R.appraisal(_results(), lang)
    assert R.T[lang]["worse"] in table and "40.0 %" in table
    assert "S2" not in table  # not evaluated here, so not shown


def test_both_languages_show_the_same_numbers():
    import re

    en, tr = (R.impact(_results(), x) for x in ("en", "tr"))
    digits = re.compile(r"[−\d.,]+ … [−\d.,]+")
    assert digits.findall(en) == digits.findall(tr) and len(digits.findall(en)) == 18


def test_every_option_exists_in_both_languages():
    for o in R.OPTIONS.values():
        assert len(o["en"]) == len(o["tr"]) == 4


def test_the_dashboard_gets_the_options_and_the_yearly_ranges():
    s = R.summary(_results())
    assert [o["strategy"] for o in s["options"]] == [
        "b1", "s1_acyclic", "s1_acyclic|street_package"]  # fmt: skip
    assert [i["strategy"] for i in s["impact"]] == [o["strategy"] for o in s["options"]]
    low, high = s["impact"][0]["delay_veh_h_per_day"]
    assert (low, high) == (2 * 180, 2 * 220)  # two peaks, 200 ± 20 veh-h each
