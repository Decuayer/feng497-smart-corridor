"""Robustness cases of the congestion study (no SUMO)."""

from types import SimpleNamespace

from corridor_ai.congestion.faults import LinkLoss, SensorFaults, with_faults
from corridor_ai.control.topology import LaneCounts

LANES = [f"e{i}_0" for i in range(400)]


def test_dead_detectors_report_nothing_and_are_the_same_for_every_strategy():
    a, b = SensorFaults(dropout=0.3, seed=7), SensorFaults(dropout=0.3, seed=7)
    dead = [ln for ln in LANES if a.read(ln, 10) == 0]
    assert 0.2 < len(dead) / len(LANES) < 0.4
    assert dead == [ln for ln in reversed(LANES) if b.read(ln, 10) == 0][::-1]


def test_bias_is_fixed_per_lane_and_noise_changes():
    bias, noise = SensorFaults(bias=0.3, seed=1), SensorFaults(noise=0.2, seed=1)
    assert len({bias.read("x_0", 100) for _ in range(20)}) == 1
    assert all(70 <= bias.read(ln, 100) <= 130 for ln in LANES)
    seen = {noise.read("x_0", 100) for _ in range(50)}
    assert len(seen) > 5 and min(seen) >= 80 and max(seen) <= 120


def test_only_the_strategy_sees_the_fault():
    lane = SimpleNamespace(
        getLastStepVehicleNumber=lambda ln: 8, getLastStepHaltingNumber=lambda ln: 8
    )
    sim = SimpleNamespace(time_s=1.0, api=SimpleNamespace(lane=lane))
    topo = SimpleNamespace(approach={})
    seen = with_faults(topo, SensorFaults(dropout=1.0))
    assert LaneCounts(seen).vehicles(sim, ("a_0",)) == 0
    assert LaneCounts(topo).vehicles(sim, ("a_0",)) == 8
    assert not hasattr(topo, "faults")


def _ctrl(phase):
    return SimpleNamespace(
        tls_ids=("a", "b"), act=lambda sim: {"a": phase, "b": phase}, reset=lambda sim: None
    )


def test_without_the_link_every_light_runs_the_local_plan():
    c = LinkLoss([_ctrl(1)], _ctrl(0), at_s=100, duration_s=50)
    got = [c.act(SimpleNamespace(time_s=t)) for t in (99, 100, 149, 150)]
    assert [g["a"] for g in got] == [g["b"] for g in got] == [1, 0, 0, 1]
