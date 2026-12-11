"""Control modes: which lights the controllers drive (sumolib only, no SUMO process)."""

import pytest

from corridor_ai.common.config import EmergencyConfig, EnvConfig, load_experiment_config
from corridor_ai.common.registry import controlled_lights, lights_on_routes, load_fixture
from corridor_ai.emergency.preemption import PreemptionManager


def test_default_mode_is_six():
    assert load_experiment_config().env.control_mode == "six"
    with pytest.raises(ValueError):
        EnvConfig(control_mode="all")


@pytest.mark.parametrize(
    ("fixture", "counts"),
    [("osm_corridor_v1", {"six": 6, "corridor": 12, "network": 24}),
     ("osm_corridor", {"six": 6, "corridor": 10, "network": 29})],  # fmt: skip
)
def test_agent_counts_per_mode(fixture, counts):
    fx = load_fixture(fixture)
    assert {m: len(controlled_lights(fx, m)) for m in counts} == counts


def test_green_wave_lights_follow_control_mode_unless_set():
    """emergency.preempt_lights widens the green wave without changing the controlled lights."""
    fx = load_fixture("osm_corridor_v1")

    def wave(**over):
        cfg = load_experiment_config("ai/configs/emergency.yaml", overrides=over)
        return set(PreemptionManager(fx, cfg, enabled=True).agent_by_tls)

    six = set(fx.agents.values())
    corridor = set(controlled_lights(fx, "corridor").values())
    assert wave() == six
    assert wave(**{"env.control_mode": "corridor"}) == corridor
    assert wave(**{"emergency.preempt_lights": "corridor"}) == corridor
    with pytest.raises(ValueError):
        EmergencyConfig(preempt_lights="eleven")


def test_named_intersections_first_and_kept_in_every_mode():
    fx = load_fixture("osm_corridor_v1")
    six = list(fx.agents.items())
    for mode in ("six", "corridor", "network"):
        ctl = controlled_lights(fx, mode)
        assert list(ctl.items())[: len(six)] == six
        others = list(ctl.items())[len(six) :]
        assert all(name == tls for name, tls in others)  # other lights: named by TLS id
        assert len(set(ctl.values())) == len(ctl)


def test_corridor_mode_controls_every_light_on_both_routes():
    import sumolib

    fx = load_fixture("osm_corridor_v1")
    net = sumolib.net.readNet(str(fx.net))
    on_routes = set(lights_on_routes(net, fx.corridor_routes.values()))
    assert on_routes == set(controlled_lights(fx, "corridor").values())
    assert set(controlled_lights(fx, "corridor").values()) <= set(
        controlled_lights(fx, "network").values()
    )
