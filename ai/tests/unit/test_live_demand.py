"""Live twin mode (ADR 0008): camera bins set only the simulated demand (no SUMO needed)."""

import ast
from pathlib import Path

import pytest

from corridor_ai.bridge import live_demand as L

LANES = {"north_east_1": "T", "north_east_2": "T", "north_east_2_1": "Z"}
NOW = 1_800_000_000.0  # a fixed wall clock


def bin_(age_s=60, t1=400.0, t2=500.0, z=200.0, window_s=300):
    from datetime import UTC, datetime

    start = datetime.fromtimestamp(NOW - age_s - window_s, UTC).isoformat()
    return {
        "bin_start": start,
        "window_s": window_s,
        "lanes": [
            {"lane_id": "north_east_1", "flow_veh_h": t1},
            {"lane_id": "north_east_2", "flow_veh_h": t2},
            {"lane_id": "north_east_2_1", "flow_veh_h": z},
        ],
    }


class OnlyInsertion:
    """A TraCI stand-in that allows route.add and vehicle.add and fails on anything else."""

    def __init__(self):
        self.routes, self.vehicles = {}, []
        api = self

        class Route:
            def add(self, rid, edges):
                api.routes[rid] = edges

        class Vehicle:
            def add(self, vid, rid, typeID, depart):
                api.vehicles.append((vid, rid, typeID, depart))

        self.route, self.vehicle = Route(), Vehicle()

    def __getattr__(self, name):
        raise AssertionError(f"live demand touched traci.{name}")


FLOWS = [L.Flow(0, 3600, 0.05, ("a", "T", "b"), "mix"), L.Flow(0, 3600, 0.05, ("c", "Z"), "mix")]


def demand(bins):
    return L.LiveDemand(fetch=lambda: bins, flows=FLOWS, lanes=LANES, seed=1)


def test_lanes_of_one_edge_are_summed_and_null_lanes_not_used():
    assert L.latest_targets([bin_()], LANES) == {"T": 900.0, "Z": 200.0}
    assert L.latest_targets([bin_(t2=None)], LANES) == {"Z": 200.0}


def test_extra_vehicles_make_up_the_difference_to_the_profile():
    d = demand([bin_(t1=900.0, t2=900.0)])  # T: target 1800 veh/h, profile 180 veh/h
    assert "follows the latest 5-min bin" in d.refresh(NOW) and d.online
    api = OnlyInsertion()
    n = sum(d.step(api, t) for t in range(3600))
    assert 1450 < n < 1800  # about (1800 - 180) + (200 - 180) per hour, Poisson
    assert all(v[2] == "mix" and v[3] == "now" for v in api.vehicles)
    assert set(map(tuple, api.routes.values())) <= {f.edges for f in FLOWS}


def test_a_camera_below_the_profile_removes_nothing():
    d = demand([bin_(t1=50.0, t2=50.0, z=10.0)])
    d.refresh(NOW)
    api = OnlyInsertion()
    assert sum(d.step(api, t) for t in range(600)) == 0 and sorted(d.below_profile) == ["T", "Z"]


@pytest.mark.parametrize("bins", [[], [bin_(age_s=3600)], [bin_(window_s=60)]])
def test_no_recent_5min_bin_means_offline_and_the_profile_only(bins):
    d = demand([bin_()])
    d.refresh(NOW)
    d.fetch = lambda: bins
    msg = d.refresh(NOW)
    assert d.online is False and "falls back to the IZUM profile" in msg
    assert sum(d.step(OnlyInsertion(), t) for t in range(300)) == 0
    assert d.refresh(NOW) is None  # one event per change, not per read


def test_a_failing_read_counts_as_offline():
    def broken():
        raise OSError("backend down")

    d = L.LiveDemand(fetch=broken, flows=FLOWS, lanes=LANES)
    d.refresh(NOW)
    assert d.online is False and d.targets == {}


def test_live_demand_cannot_reach_control():
    """ADR 0008 rule 2: the module has no path to signals, control topics or controllers."""
    src = Path(L.__file__).read_text("utf-8")
    tree = ast.parse(src)
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    imported |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any(
        m.startswith(
            (
                "corridor_ai.marl",
                "corridor_ai.control",
                "corridor_ai.emergency",
                "corridor_ai.bridge.runner",
                "paho",
            )
        )
        for m in imported
    )
    docs = {
        id(b[0].value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Module | ast.FunctionDef | ast.ClassDef)
        and (b := n.body)
        and isinstance(b[0], ast.Expr)
        and isinstance(b[0].value, ast.Constant)
    }
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    used |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    used |= {
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
    }
    for word in ("signal_command", "control/", "trafficlight", "setPhase", "setRedYellowGreen"):
        assert not any(word in u for u in used), word
    traci_domains = {
        n.attr
        for n in ast.walk(tree)
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "api"
    }
    assert traci_domains == {"route", "vehicle"}  # insertion only
