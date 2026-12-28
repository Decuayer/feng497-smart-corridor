"""Yearly impact estimate (no SUMO)."""

import pytest
import yaml

from corridor_ai.common.paths import CONFIG_DIR
from corridor_ai.congestion import impact as I


def _year(delay):
    peak = I.Peak(delay, (10.0, 20.0), (0.5, 1.0), 40_000)
    return I.per_year([peak, peak], (240, 250), (1.0, 1.5), (100, 200), (70, 80))


def test_two_peaks_a_day_and_nothing_else():
    y = _year((800.0, 1000.0))
    assert y["delay_veh_h_per_day"] == (1600, 2000)
    assert y["delay_veh_h"] == (1600 * 240, 2000 * 250)
    assert y["co2_t_per_day"] == pytest.approx((0.8, 1.6))  # 2 x 40,000 km x 10..20 g
    assert y["fuel_l"] == pytest.approx((400 * 240, 800 * 250))
    assert y["time_tl"] == (1600 * 240 * 1.0 * 100, 2000 * 250 * 1.5 * 200)


def test_an_interval_around_zero_stays_around_zero():
    assert I.ci(-100, 150) == (-50, 250)
    lo, hi = _year(I.ci(-100, 150))["time_tl"]
    assert lo == -100 * 250 * 1.5 * 200 and hi > 0  # the worst case uses the largest factors


def test_every_input_is_a_range_with_a_source():
    cfg = yaml.safe_load((CONFIG_DIR / "impact.yaml").read_text("utf-8"))
    ranges = {k: v for k, v in cfg.items() if isinstance(v, dict)}
    assert all(v["range"][0] < v["range"][1] and len(v["source"]) > 20 for v in ranges.values())
    i = I.inputs(cfg)
    assert i["tl_per_person_h"] == pytest.approx((45777 / 225 * 0.3, 45777 / 195))
    peak = I.Peak((1.0, 2.0), (1.0, 2.0), (0.1, 0.2), 1000)
    assert all(lo < hi for lo, hi in I.per_year([peak], **i).values())
