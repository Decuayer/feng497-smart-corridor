"""Webster timings (pure)."""

import pytest
from corridor_twin.plans import Limits, phase_ratios, webster

LIM = Limits()


def test_webster_textbook_case():
    # two phases, y = 0.3 + 0.2, L = 8 s -> C0 = (1.5*8+5)/(1-0.5) = 34 s -> clamped to 40
    r = webster([0.3, 0.2], 4, LIM, (40, 120), 0.9)
    assert r.cycle_s == 40
    assert r.greens_s == (19, 13)  # (40-8) x 0.6 / 0.4
    assert not r.capped


def test_greens_stay_within_the_limits():
    for y in ([0.01, 0.6, 0.02], [0.45, 0.45], [0.0, 0.0], [0.9, 0.9, 0.9]):
        r = webster(y, 4, LIM, (40, 120), 0.9)
        assert all(LIM.min_green_s <= g <= LIM.max_green_s for g in r.greens_s)
        assert r.cycle_s == sum(r.greens_s) + 4 * len(y)


def test_oversaturated_design_flow_is_capped_and_reported():
    r = webster([0.7, 0.6], 4, LIM, (40, 120), 0.9)
    assert r.capped and r.y_total == 0.9
    assert r.cycle_s <= 120


def test_phase_ratios_split_shared_lanes():
    greens = ["GGr", "rGG"]  # lane b is served in both phases
    lane_of_link = {0: "a", 1: "b", 2: "c"}
    y = phase_ratios(greens, lane_of_link, {"a": 900, "b": 1800, "c": 360}, 1800)
    assert y == pytest.approx([0.5, 0.5])  # b counts 1/2 in each phase


def test_no_phase_is_an_error():
    with pytest.raises(ValueError):
        webster([], 4, LIM, (40, 120), 0.9)
