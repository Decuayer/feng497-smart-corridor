"""Scenario names, demand sources and the runtime status block (ADR 0009), without SUMO."""

import pytest

from corridor_ai.bridge.messages import build
from corridor_ai.bridge.runtime import Runtime, demand_source, fixture_scenario, scenario_fixture
from corridor_ai.common.registry import load_fixture


@pytest.mark.parametrize("scenario", ["base", "am_peak", "pm_peak", "incident", "live_camera"])
def test_every_contract_scenario_has_a_fixture(scenario):
    assert load_fixture(scenario_fixture(scenario)).name.startswith("izmir_twin_v1")


def test_names_and_sources():
    assert scenario_fixture("camera_calibrated_20261218_am") == (
        "izmir_twin_v1_camera_calibrated_20261218_am"
    )
    assert fixture_scenario("izmir_twin_v1_am_peak") == "am_peak"
    assert fixture_scenario("izmir_twin_v1") == "base"
    assert demand_source("live_camera", "izmir_twin_v1") == "live_camera"
    assert demand_source("camera_calibrated_x", "izmir_twin_v1_camera_calibrated_x") == (
        "recorded_camera"
    )
    assert demand_source("base", "osm_corridor_v1") == "synthetic"
    with pytest.raises(ValueError):
        scenario_fixture("../../etc")


class FakeBridge:
    active, pending, notice, fallback = "webster", "dqn", None, False


def test_runtime_block_is_a_valid_device_status():
    rt = Runtime("izmir_twin_v1", speed=12)
    rt.last_command = {"command_id": "0b7e5d4a-8a3c-4a3f-9f0e-2c6d1b9e7a11",
                       "command": "set_controller", "result": "pending"}  # fmt: skip
    p = rt.payload(FakeBridge(), 61.0)
    assert p["speed"] == 8.0 and p["controller_pending"] == "dqn"
    build("device_status", {"device_id": "ai-bridge", "status": "online", "runtime": p})


def test_camera_calibrated_scenario_needs_its_built_demand(tmp_path, monkeypatch):
    """A recorded camera session becomes a fixture only once simulation/ built its demand."""
    import corridor_ai.common.registry as R

    with pytest.raises(KeyError, match="no camera-calibrated scenario"):
        R.load_fixture("izmir_twin_v1_camera_calibrated_20991231_never")
    routes = tmp_path / "x.rou.xml.gz"
    routes.write_bytes(b"")
    monkeypatch.setattr(R, "resolve", lambda p, base: routes if "camera" in str(p) else
                        R.Path(base, p).resolve())  # fmt: skip
    fx = R.load_fixture("izmir_twin_v1_camera_calibrated_20261218_morning")
    assert fx.demand["path"] == str(routes) and fx.agents == R.load_fixture("izmir_twin_v1").agents
