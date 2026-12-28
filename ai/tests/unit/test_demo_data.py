"""Demo data helpers (no SUMO)."""

from types import SimpleNamespace

from corridor_ai.reporting.demo_data import _route_pos


def api_at(road, pos):
    vehicle = SimpleNamespace(getRoadID=lambda _: road, getLanePosition=lambda _: pos)
    return SimpleNamespace(vehicle=vehicle)


START = {"a": 0.0, "b": 100.0, "c": 250.0}  # edge lengths 100, 150, ...


def test_position_counts_edge_lengths_like_the_light_positions():
    assert _route_pos(api_at("b", 20.0), "ev", START, 0.0) == 120.0
    assert _route_pos(api_at("c", 5.0), "ev", START, 120.0) == 255.0


def test_inside_a_junction_or_off_the_route_the_last_value_is_kept():
    assert _route_pos(api_at(":j_0", 3.0), "ev", START, 98.0) == 98.0
    assert _route_pos(api_at("elsewhere", 3.0), "ev", START, 98.0) == 98.0


def test_position_never_goes_back():
    assert _route_pos(api_at("a", 10.0), "ev", START, 50.0) == 50.0


def test_the_recording_clears_the_same_lights_as_the_live_demo():
    """It once used the six pilots only and showed a much weaker green wave than the live demo."""
    from corridor_ai.bridge.runner import live_overrides
    from corridor_ai.common.config import load_experiment_config
    from corridor_ai.common.registry import controlled_lights, load_fixture

    cfg = load_experiment_config("ai/configs/emergency.yaml", overrides=live_overrides())
    assert cfg.env.control_mode == cfg.emergency.preempt_lights == "network"
    fx = load_fixture("izmir_twin_v2_pm_peak_100")
    assert len(controlled_lights(fx, "network")) > len(controlled_lights(fx, "corridor")) > 6
