"""Strategies of the congestion study on fakes (no SUMO)."""

import math

import pytest

from corridor_ai.common.config import SignalLimits
from corridor_ai.congestion import gates as G
from corridor_ai.congestion import kpi as K
from corridor_ai.congestion.strategies import StrategySpec, route_flows
from corridor_ai.control.coordinated import (
    Link,
    TimedPlan,
    TimedPlanController,
    coordinate,
    splits_for_cycle,
)
from corridor_ai.control.gating import GateParams, PerimeterGate
from corridor_ai.control.max_pressure import MaxPressure, MaxPressureParams
from corridor_ai.control.spillback_guard import GuardParams, SpillbackGuard
from corridor_ai.control.topology import LightTopology, Movement, Topology
from corridor_ai.sim.phase_machine import PhaseMachine
from corridor_ai.sim.safety_monitor import SafetyMonitor
from corridor_ai.sim.tls_model import TLSModel

LIM = SignalLimits()


class Lanes:
    def __init__(self):
        self.n, self.h, self.w = {}, {}, {}

    def getWaitingTime(self, ln):
        return self.w.get(ln, 0.0)

    def getLastStepVehicleNumber(self, ln):
        return self.n.get(ln, 0)

    def getLastStepHaltingNumber(self, ln):
        return self.h.get(ln, 0)


class Edges:
    def __init__(self):
        self.n = 0

    def getLastStepVehicleNumber(self, _):
        return self.n


class Sim:
    """One light with two phases: a -> x (phase 0) and b -> y (phase 1)."""

    def __init__(self):
        self.api = self
        self.lane, self.edge = Lanes(), Edges()
        self.time_s = 0.0
        self.machines = {"t": PhaseMachine("t", ("Gr", "rG"), LIM)}

    def run(self, ctrl, seconds):
        states = []
        for _ in range(seconds):
            for tls, k in ctrl.act(self).items():
                self.machines[tls].request(k)
            states.append(self.machines["t"].next_state())
            self.time_s += 1
        return states


def topology():
    a, b = Movement(0, "a", "x"), Movement(1, "b", "y")
    light = LightTopology("t", (a, b), (((a, 1.0),), ((b, 1.0),)))
    one = {ln: (ln,) for ln in "abxy"}
    return Topology({"t": light}, {k: one[k] for k in "ab"}, {k: one[k] for k in "xy"},
                    {ln: 75.0 for ln in "abxy"})  # fmt: skip


class Keep:
    tls_ids = ("t",)

    def __init__(self, answer=None):
        self.answer = answer or {}

    def reset(self, sim):
        pass

    def act(self, sim):
        return dict(self.answer)


def test_max_pressure_switches_to_the_longer_queue_after_min_green():
    sim = Sim()
    sim.lane.n = {"a": 1, "b": 8}
    states = sim.run(MaxPressure({}, topology(), ("t",), MaxPressureParams(hold_s=20)), 40)
    assert states[:20] == ["Gr"] * 20  # a green with vehicles is held: a switch costs 4 s
    assert "rG" in states


def test_max_pressure_never_feeds_a_full_exit():
    sim = Sim()
    sim.lane.n = {"a": 2, "b": 9, "y": 10}
    sim.lane.h = {"y": 10}  # ten standing cars fill 75 m
    states = sim.run(MaxPressure({}, topology(), ("t",), MaxPressureParams()), 50)
    assert set(states) == {"Gr"}


def test_fair_variant_serves_a_long_waiting_side_street_before_the_red_cap():
    def fifty_seconds(wait_s):  # shorter than the green limit, which would force a change
        sim = Sim()
        sim.lane.n, sim.lane.w = {"a": 8, "b": 2}, {"b": 2 * 90.0}
        ctrl = MaxPressure({}, topology(), ("t",), MaxPressureParams(wait_s=wait_s))
        return set(sim.run(ctrl, 50))

    assert fifty_seconds(0) == {"Gr"}
    assert "rG" in fifty_seconds(20)


def test_fair_variant_leans_towards_the_coordinated_plan():
    plan = TimedPlanController({"t": TimedPlan((26, 26))})  # phase 1 from second 30
    sim = Sim()
    sim.lane.n = {"a": 6, "b": 6}
    assert set(sim.run(MaxPressure({}, topology(), ("t",), MaxPressureParams()), 60)) == {"Gr"}
    sim = Sim()  # a fresh light: the first run ends at the green limit
    sim.lane.n = {"a": 6, "b": 6}
    biased = MaxPressure({}, topology(), ("t",), MaxPressureParams(plan_bias=0.5), plan)
    states = sim.run(biased, 60)
    assert "rG" in states and states.index("rG") >= 30


def test_a_plan_light_follows_its_plan_whatever_the_queues():
    plan = TimedPlanController({"t": TimedPlan((26, 26))})
    sim = Sim()
    sim.lane.n = {"a": 50}
    states = sim.run(
        MaxPressure({}, topology(), ("t",), MaxPressureParams(plan_lights=("t",)), plan), 120
    )
    assert 40 <= states.count("rG") <= 56
    with pytest.raises(ValueError, match="need the B1 plans"):
        MaxPressure({}, topology(), ("t",), MaxPressureParams(plan_bias=0.1))


def test_guard_leaves_a_blocked_phase_and_keeps_the_signal_limits():
    sim = Sim()
    sim.lane.n, sim.lane.h = {"a": 9, "b": 4, "x": 10}, {"x": 10}
    guard = SpillbackGuard(Keep(), topology(), ("t",), GuardParams())
    states = sim.run(guard, 15)
    assert states[:10] == ["Gr"] * 10 and states[10:13] == ["yr"] * 3 and states[13] == "rr"
    assert states[14] == "rG" and guard.interventions == 1


def test_guard_changes_nothing_without_a_better_phase():
    sim = Sim()
    sim.lane.n, sim.lane.h = {"a": 9, "x": 10}, {"x": 10}
    guard = SpillbackGuard(Keep(), topology(), ("t",), GuardParams())
    assert set(sim.run(guard, 40)) == {"Gr"} and guard.interventions == 0


def test_gate_regulator_closes_over_and_reopens_under_the_critical_accumulation():
    g = PerimeterGate(Keep(), ["e"], {"t": frozenset({0})}, GateParams(n_critical=100))
    assert g.regulate(50) == 1.0
    closed = [g.regulate(n) for n in (95, 130, 160)]
    assert closed[-1] < 0.5 and all(u >= g.p.u_min for u in closed)
    assert g.regulate(40) > closed[-1]


def test_gate_shortens_the_inbound_green_but_not_below_the_minimum():
    sim = Sim()
    g = PerimeterGate(Keep(), ["e"], {"t": frozenset({0})}, GateParams(n_critical=10, u_min=0.0))
    sim.edge.n = 100
    g.regulate(10)  # previous value under n*: the jump to 100 closes the gate at t = 0
    states = sim.run(g, 16)
    assert states[:10] == ["Gr"] * 10 and states[-1] == "rG"


def test_splits_fill_the_cycle_within_the_limits():
    assert splits_for_cycle([0.6, 0.2], 100, LIM) == (60, 32)
    assert sum(splits_for_cycle([0.5, 0.01, 0.3], 120, LIM)) == 108
    assert min(splits_for_cycle([0.5, 0.0, 0.3], 120, LIM)) >= 10
    with pytest.raises(ValueError):
        splits_for_cycle([0.5, 0.5], 20, LIM)


def test_offsets_let_the_platoon_meet_green():
    plans = {"u": TimedPlan((40, 42)), "d": TimedPlan((30, 52))}
    out = coordinate(plans, [Link("u", 0, "d", 1, 900, 25)], LIM)
    start = (out["d"].offset_s + out["d"].start_of(1, LIM)) % 90
    assert start == (out["u"].offset_s + 25) % 90


def test_timed_plan_keeps_its_cycle_and_passes_the_safety_monitor():
    sim = Sim()
    ctrl = TimedPlanController({"t": TimedPlan((30, 22), 7)})
    model = TLSModel("t", 2, ("Gr", "rG"), (30.0, 22.0), (("a",), ("b",)), (("a",), ("b",)),
                     ("a", "b"), {"a": 75.0, "b": 75.0}, frozenset({(0, 1)}))  # fmt: skip
    mon = SafetyMonitor({"t": model}, LIM)
    states = sim.run(ctrl, 600)
    for t, s in enumerate(states):
        mon.observe(t + 1.0, {"t": s})
    mon.finalize(600.0)
    assert mon.count == 0
    starts = [t for t in range(1, 600) if states[t] == "rG" and states[t - 1] != "rG"]
    assert {b - a for a, b in zip(starts[1:], starts[2:], strict=False)} == {60}


def test_strategy_names_round_trip():
    for name in ("b0", "s1_acyclic@six+guard", "s3_marl+guard+gate", "b2+gate"):
        assert str(StrategySpec.parse(name)) == name
    with pytest.raises(ValueError):
        StrategySpec.parse("b0+turbo")


def test_los_bounds():
    assert [K.los(x) for x in (10, 10.1, 35, 55, 80, 80.1)] == ["A", "B", "C", "D", "E", "F"]
    assert K.los(math.nan) == "-"


def test_route_walk_uses_the_interval_in_which_the_probe_arrives():
    ivs = [(0.0, {"a": {"traveltime": 290.0}, "b": {"traveltime": 10.0}}),
           (300.0, {"a": {"traveltime": 10.0}, "b": {"traveltime": 100.0}})]  # fmt: skip
    times = K.walk_route(ivs, ["a", "b"], {"a": 5.0, "b": 5.0})
    assert times[0] == 300.0  # reaches b at 290 s, still in the first interval
    assert times[1] == 390.0  # reaches b at 350 s, in the second one
    assert K.percentile([1.0, 2.0, 3.0], 0.5) == 2.0


def test_frozen_ring_needs_a_cycle_without_outflow():
    full = {"occupancy": 80.0, "left": 0.0}
    succ = {"a": ["b"], "b": ["c"], "c": ["a"]}
    assert K.frozen_rings([(0.0, {e: full for e in "abc"})], succ)[0]["edges"] == ["a", "b", "c"]
    moving = {"a": full, "b": full, "c": {"occupancy": 80.0, "left": 3.0}}
    assert K.frozen_rings([(0.0, moving)], succ) == []


def test_recovery_time():
    mfd = [(0, 50, 0, 0), (60, 120, 0, 0), (120, 110, 0, 0), (180, 90, 0, 0)]
    assert K.recovery_time(mfd, 100, 60) == 60
    assert K.recovery_time(mfd, 80, 60) is None  # never recovers within the run
    assert K.recovery_time(mfd, 200, 60) == 0


def test_core_is_the_hull_plus_a_margin():
    poly = G.hull([(0, 0), (100, 0), (100, 100), (0, 100), (50, 50)])
    assert len(poly) == 4
    assert G.inside((50, 50), poly) and not G.inside((150, 50), poly)
    assert G.inside((105, 50), poly, 10)


def test_gates_are_lights_with_an_inbound_and_another_phase():
    assert G.gate_phases(topology(), {"x"}) == {"t": frozenset({0})}
    assert G.gate_phases(topology(), {"x", "y"}) == {}  # nothing could take the saved green


def test_critical_accumulation_of_the_core():
    pts = [(n, q) for n, q in ((10, 5), (30, 9), (50, 4)) for _ in range(3)]
    assert G.critical_accumulation(pts, 20) == {"n_critical": 30, "outflow": 9, "reached": True}


def test_route_flows_average_over_the_design_hour_only(tmp_path):
    f = tmp_path / "x.rou.xml"
    flow = '<flow id="{}" begin="{}" end="{}" period="exp({})"><route edges="a b"/></flow>'
    rows = flow.format(1, 0, 1800, 0.1) + flow.format(2, 1800, 5400, 0.2)
    f.write_text(f"<routes>{rows}</routes>")
    assert route_flows(f, 1800, 5400) == [(["a", "b"], pytest.approx(720))]
    assert route_flows(f)[0][1] == pytest.approx((360 * 1800 + 720 * 3600) / 5400)
