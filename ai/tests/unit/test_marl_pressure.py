"""S3 state and reward on fakes (no SUMO)."""

import numpy as np
import pytest

from corridor_ai.common.config import EnvConfig, RewardConfig, SignalLimits
from corridor_ai.control.topology import LightTopology, Movement, Topology
from corridor_ai.marl.observations import observation_size
from corridor_ai.marl.pressure import CongestionState, PressureReward, extra_size, neighbours
from corridor_ai.sim.phase_machine import PhaseMachine


class Lane:
    def __init__(self):
        self.ids = {}

    def getLastStepVehicleIDs(self, ln):
        return self.ids.get(ln, ())

    def getLastStepVehicleNumber(self, ln):
        return len(self.ids.get(ln, ()))

    getLastStepHaltingNumber = getLastStepVehicleNumber


class Sim:
    def __init__(self):
        self.lane, self.time_s = Lane(), 0.0
        self.api = self
        self.machines = {"t": PhaseMachine("t", ("Gr", "rG"), SignalLimits())}


def topo():
    def light(t, a, b):
        ms = (Movement(0, *a), Movement(1, *b))
        return LightTopology(t, ms, (((ms[0], 1.0),), ((ms[1], 1.0),)))

    lanes = ["a", "b", "x", "y", "z"]
    return Topology(
        {"t": light("t", ("a", "x"), ("b", "y")), "d": light("d", ("x", "z"), ("y", "z"))},
        {ln: (ln,) for ln in "abxy"}, {ln: (ln,) for ln in "xyz"},
        {ln: 75.0 for ln in lanes})  # fmt: skip


def test_neighbours_follow_the_traffic():
    assert neighbours(topo()) == {"t": ((), ("d",)), "d": (("t",), ())}


def test_features_show_the_blocked_exit():
    sim = Sim()
    sim.lane.ids = {"a": range(5), "x": range(10)}
    f = CongestionState(topo()).features(sim, "t", 3)
    assert f.shape == (extra_size(3),)
    used, blocked, press, near = f[:3], f[3:6], f[6:9], f[9:]
    assert list(used) == [1, 0, 0] and list(blocked) == [1, 0, 0]
    assert press[0] == pytest.approx(0.25) and press[1] == pytest.approx(0.5)
    assert near[0] == 0 and near[1] == pytest.approx(0.5)


def test_reward_punishes_spillback_and_pays_for_departures():
    sim = Sim()
    r = PressureReward("t", CongestionState(topo()), RewardConfig(kind="pressure"), sim)
    sim.lane.ids = {"a": ("v1", "v2")}
    r.observe_second(sim.api)
    sim.time_s = 1.0
    sim.lane.ids = {"a": ("v2",)}
    r.observe_second(sim.api)
    good, info = r.pop_reward()
    assert info["throughput"] == pytest.approx(1 / 2) and info["spillback"] == 0
    sim.time_s = 2.0
    sim.lane.ids = {"a": ("v2",), "x": range(10)}
    r.observe_second(sim.api)
    bad, info = r.pop_reward()
    assert info["spillback"] == 1 and bad < good


def test_defaults_keep_the_v1_formulation():
    assert EnvConfig().obs_version == 1 and RewardConfig().kind == "queue"
    assert observation_size(4, 6) == 29
    assert observation_size(4, 6, 2) == 29 + extra_size(4)
    with pytest.raises(ValueError):
        RewardConfig(kind="other")
    assert np.isfinite(RewardConfig().w_pressure)


def test_curriculum_raises_the_upper_demand_limit():
    from corridor_ai.common.config import DQNConfig
    from corridor_ai.marl.train import scale_range

    c = DQNConfig(episodes=100, train_scale_min=0.8, train_scale_max=1.2, curriculum_fraction=0.5)
    assert scale_range(c, 25) == pytest.approx((0.8, 1.0))
    assert scale_range(c, 50) == scale_range(c, 100) == pytest.approx((0.8, 1.2))
    off = DQNConfig(episodes=100, train_scale_min=0.8, train_scale_max=1.3)
    assert scale_range(off, 1) == pytest.approx((0.8, 1.3))
