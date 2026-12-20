"""Pure parts of the v2 validation (no SUMO)."""

from corridor_twin import validate_v2 as W


def test_critical_accumulation_is_the_production_maximum():
    pts = [(n, p) for n, p in [(50, 100), (150, 200), (250, 150)] for _ in range(3)]
    c = W.critical_accumulation(pts)
    assert c["vehicles"] == 150 and c["reached"]


def test_a_rising_curve_is_reported_as_not_reached():
    c = W.critical_accumulation([(n, n) for n in (50, 150, 250) for _ in range(3)])
    assert c["vehicles"] == 250 and not c["reached"]


def test_rare_bins_do_not_set_the_maximum():
    pts = [(50, 100)] * 3 + [(150, 90)] * 3 + [(450, 999)]
    assert W.critical_accumulation(pts)["vehicles"] == 50


def test_mfd_point_units():
    ivs = [(0.0, {"a": {"sampledSeconds": 3000.0, "speed": 10.0}})]
    assert W.mfd_points(ivs) == [(0.0, 10.0, 360.0)]  # 10 vehicles at 36 km/h
