import pytest

from corridor_ai.reporting.areas import summarise


def run(strategy, seed, delay):
    return {"scenario": "am", "strategy": strategy, "seed": seed, "total_delay_veh_h": delay,
            "side_street_delay_p95_s": 10.0, "pilots": {"a": {"delay_s": 5.0}},
            "network_speed_kmh": 30.0, "teleports": 1, "safety_violations": 0}  # fmt: skip


def test_the_change_is_paired_by_seed():
    rows = [run("b0", s, d) for s, d in ((1, 100), (2, 200), (3, 300))]
    rows += [run("s1", s, d) for s, d in ((3, 270), (1, 70), (2, 170))]
    got = summarise(rows)["am"]
    delay = got["strategies"]["s1"]["total_delay_veh_h"]
    assert got["seeds"] == [1, 2, 3]
    assert delay["change_pct"] == -15.0 and delay["change_ci95_pct"] == 0.0  # 30 less every time
    assert "change_pct" not in got["strategies"]["b0"]["total_delay_veh_h"]
    assert got["strategies"]["s1"]["teleports"] == 3


def test_missing_seeds_are_an_error():
    with pytest.raises(ValueError, match="not the seeds"):
        summarise([run("b0", 1, 1), run("b0", 2, 1), run("s1", 1, 1)])


def test_a_value_that_was_never_measured_is_null_not_zero():
    rows = [run("b0", s, 1) | {"side_street_delay_p95_s": float("nan")} for s in (1, 2)]
    assert summarise(rows)["am"]["strategies"]["b0"]["side_street_delay_p95_s"] is None
