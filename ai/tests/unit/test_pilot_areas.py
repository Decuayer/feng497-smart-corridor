"""Further pilot areas come from configuration and stay out of the six-pilot contract."""

import sys

from corridor_ai.common.paths import REPO_ROOT
from corridor_ai.common.registry import area_intersection_ids, intersection_ids, load_fixture
from corridor_ai.congestion.evaluate import _portfolio

sys.path.insert(0, str(REPO_ROOT / "scripts"))
from validate_contracts import check_areas  # noqa: E402

LIGHTS = ["yesilyurt", "sokak_510", "kostence_koprusu", "eski_izmir"]


def test_area_b_is_a_fixture_with_its_own_lights_and_routes():
    fx = load_fixture("izmir_pilot_b_am_peak_100")
    assert list(fx.agents) == LIGHTS
    assert set(LIGHTS) < set(area_intersection_ids())
    assert not set(LIGHTS) & set(intersection_ids())  # no message can address them
    assert set(_portfolio("izmir_pilot_b")["routes"]) == set(fx.corridor_routes)


def test_validator_rejects_a_bad_area():
    light = {"id": "a", "actuation": "hil", "location": {"lat": 5.0, "lon": 1.0}}
    area = {"id": "x", "demand": "assumed", "intersections": [light],
            "bbox": {"lat_min": 0, "lat_max": 2, "lon_min": 0, "lon_max": 2}}  # fmt: skip
    found = " ".join(check_areas({"areas": [area]}, ["a"], "[a-z_]+"))
    assert "duplicate" in found and "sim_only" in found and "outside" in found
