"""Camera-calibrated scenario helpers (no SUMO)."""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from corridor_twin import camera as C

IST = ZoneInfo("Europe/Istanbul")


def bin_(flows):
    return {"bin_start": "2026-12-18T06:00:00Z", "lanes": [
        {"id": lane, "flow_veh_h": f, "inbound_by_class": {"car": 10}} for lane, f in flows.items()
    ]}  # fmt: skip


LANES = {"north_east_1": "T", "north_east_2": "T", "north_east_2_1": "Z"}


def test_lanes_of_one_edge_are_summed_and_unknown_lanes_ignored():
    series, classes, filled = C.edge_series(
        [bin_({"north_east_1": 400, "north_east_2": 500, "north_east_2_1": 200, "other": 9})],
        LANES,
    )
    assert series == {"T": [900.0], "Z": [200.0]}
    assert classes == {"T": {"car": 20}, "Z": {"car": 10}} and filled == []


def test_a_bin_with_too_little_observed_time_takes_the_mean_of_the_usable_ones():
    bins = [
        bin_({"north_east_1": 400, "north_east_2": 500}),
        bin_({"north_east_1": None, "north_east_2": 500}),  # one lane unknown: edge unknown
        bin_({"north_east_1": 300, "north_east_2": 400}),
    ]
    series, _, filled = C.edge_series(bins, LANES)
    assert series["T"] == [900.0, 800.0, 700.0] and filled == [1]


def test_net_counts_take_the_crossings_against_the_lane_off():
    lane = {"id": "north_east_2_1", "flow_veh_h": 500.0, "inbound": 50, "outbound": 10}
    bins = [{"bin_start": "2026-12-24T06:00:00Z", "lanes": [lane]}]
    assert C.edge_series(bins, LANES)[0] == {"Z": [500.0]}
    assert C.edge_series(bins, LANES, net_counts=True)[0] == {"Z": [400.0]}


def test_an_edge_without_any_usable_bin_is_refused():
    with pytest.raises(ValueError, match="no usable"):
        C.edge_series([bin_({"north_east_2_1": None})], LANES)


@pytest.mark.parametrize(
    ("clock", "hour"),
    [("09:00", "am"), ("06:29", "off_peak"), ("12:00", "off_peak"), ("16:10", "pm"),
     ("19:00", "off_peak")],
)  # fmt: skip
def test_hour_of_the_izum_profile(clock, hour):
    h, m = map(int, clock.split(":"))
    assert C.hour_for(datetime(2026, 12, 18, h, m, tzinfo=IST)) == hour


def test_scenario_name_matches_the_contract_pattern():
    import re

    name = C.scenario_name(Path("20261218T0600Z_morning"), datetime(2026, 12, 18, 9, tzinfo=IST))
    assert name == "camera_calibrated_20261218_morning"
    assert re.fullmatch(r"camera_calibrated_[a-z0-9_]{1,48}", name)


def test_camera_lanes_map_to_twin_edges_from_the_contract_registry():
    edges = C.lane_edges()
    assert edges["north_east_1"] == edges["north_east_2"] == "1304275014"  # Talatpasa inbound
    assert edges["north_east_2_1"] == "634192220"  # Ziya Gokalp link
