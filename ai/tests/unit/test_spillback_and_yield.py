"""Issue #4 spillback guard, issue #5 yielding scenario, 302 rerun evaluation helpers (no SUMO)."""

from __future__ import annotations

import types

import numpy as np
import pytest

from corridor_ai.common.config import EmergencyConfig, load_experiment_config
from corridor_ai.common.registry import load_fixture
from corridor_ai.emergency.evaluate import gridlocked, merge_shards, summarise
from corridor_ai.emergency.preemption import ActivePreemption, PreemptionManager
from corridor_ai.emergency.scenario import write_ev_routes

FX = load_fixture("toy_corridor")


def _cfg(**over):
    return load_experiment_config(
        "ai/configs/emergency.yaml", overrides={"fixture": FX.name, **over}
    )


class FakeSim:
    """Just enough of CorridorSim for the spillback checks."""

    def __init__(self, manager, edge_halted=None, lane_halted=None, lane_len=100.0):
        self.time_s = 500.0
        self.edge_halted = edge_halted or {}
        self.lane_halted = lane_halted or {}
        self.models = {tls: types.SimpleNamespace(incoming_lanes=lanes)
                       for tls, lanes in _incoming(manager).items()}  # fmt: skip
        self.api = types.SimpleNamespace(
            edge=types.SimpleNamespace(
                getLastStepHaltingNumber=lambda e: self.edge_halted.get(e, 0)
            ),
            lane=types.SimpleNamespace(getLength=lambda ln: lane_len),
        )

    def lane_halting(self, lane):
        return self.lane_halted.get(lane, 0)


def _incoming(manager):
    lanes: dict[str, set] = {}
    for mv in manager.net.movements.values():
        lanes.setdefault(mv.tls_id, set()).update(mv.in_lanes)
    return {k: tuple(sorted(v)) for k, v in lanes.items()}


def _corridor_movement(manager):
    edges = FX.corridor_edges
    for a, b in zip(edges, edges[1:], strict=False):
        mv = manager.net.movements.get((a, b))
        if mv and mv.tls_id in manager.agent_by_tls:
            return mv
    raise AssertionError("no corridor movement")


def _manager(**over):
    return PreemptionManager(FX, _cfg(**over), enabled=True)


def _capacity(manager, edge):
    em = manager.em
    return (
        manager.net.edge_length[edge] * manager.net.edge_lanes[edge] / em.spillback_vehicle_length_m
    )


def test_exit_jam_threshold():
    m = _manager()
    mv = _corridor_movement(m)
    cap = _capacity(m, mv.out_edge)
    low = FakeSim(m, edge_halted={mv.out_edge: int(0.5 * cap)})
    high = FakeSim(m, edge_halted={mv.out_edge: int(np.ceil(0.8 * cap))})
    assert not m._exit_jammed(low, mv)
    assert m._exit_jammed(high, mv)


def test_cross_jam_ignores_the_evs_own_approach():
    m = _manager()
    mv = _corridor_movement(m)
    own = mv.in_lanes[0]
    other = next(ln for ln in _incoming(m)[mv.tls_id] if ln not in mv.in_lanes)
    cap = 100.0 / m.em.spillback_vehicle_length_m
    assert not m._cross_jammed(FakeSim(m, lane_halted={own: 99}), mv.tls_id, mv)
    assert m._cross_jammed(FakeSim(m, lane_halted={other: int(np.ceil(0.8 * cap))}), mv.tls_id, mv)


def _active(m, mv, hold_s):
    act = ActivePreemption(mv.tls_id, m.agent_by_tls[mv.tls_id], "ev0", "req", 0, mv, 0.0, 30.0,
                           0, 30.0, 30.0, 0.0)  # fmt: skip
    act.hold_s = hold_s
    m.active[mv.tls_id] = act


@pytest.mark.parametrize(
    "guard,exit_mode,hold,jam,expected",
    [
        (True, "none", 10, "exit", None),  # default: the exit rule is off
        (True, "all", 10, "exit", "spillback_exit"),  # "all": release at once
        (True, "lookahead", 10, "exit", None),  # the EV's next light keeps its pre-clear
        (True, "none", 10, "cross", None),  # cross jammed but below the shortened budget
        (True, "none", 30, "cross", "spillback_cross"),
        (True, "none", 30, None, None),
        (False, "all", 30, "exit", None),  # guard off: only the 90 s budget
        (False, "none", 90, None, "hold_timeout"),
    ],
)
def test_hold_release_reasons(guard, exit_mode, hold, jam, expected):
    m = _manager(**{"emergency.spillback_guard": guard, "emergency.spillback_exit": exit_mode})
    mv = _corridor_movement(m)
    _active(m, mv, hold)
    m.evs["ev0"] = _tracked(m, mv)
    other = next(ln for ln in _incoming(m)[mv.tls_id] if ln not in mv.in_lanes)
    sim = FakeSim(
        m,
        edge_halted={mv.out_edge: 10_000} if jam == "exit" else {},
        lane_halted={other: 10_000} if jam == "cross" else {},
    )
    m._enforce_hold_budget(sim)
    reasons = [r["reason"] for r in m.releases]
    assert reasons == ([expected] if expected else [])
    assert (mv.tls_id in m.active) == (expected is None)
    if expected in ("spillback_cross", "hold_timeout"):
        assert 0 in m.evs["ev0"].timed_out  # re-activation only on the nominal ETA


def _tracked(m, mv):
    from corridor_ai.emergency.preemption import Target, TrackedEV

    tg = Target(0, mv, m.agent_by_tls[mv.tls_id])
    return TrackedEV("ev0", "req", "ambulance", 1, (mv.in_edge, mv.out_edge), [tg], 0.0)


def test_spillback_config_validation():
    with pytest.raises(ValueError):
        EmergencyConfig(spillback_jam_frac=0.0)
    with pytest.raises(ValueError):
        EmergencyConfig(spillback_exit="off")
    assert EmergencyConfig().spillback_guard is False  # experimental, off by default (#4)
    assert EmergencyConfig().yielding is False


def test_yield_overlay_and_route_file(tmp_path, monkeypatch):
    import corridor_ai.emergency.scenario as scenario

    monkeypatch.setattr(scenario, "CACHE_DIR", tmp_path)
    plain = _cfg()
    yld = load_experiment_config("ai/configs/emergency.yaml", "ai/configs/emergency_yield.yaml",
                                 overrides={"fixture": FX.name})  # fmt: skip
    assert yld.emergency.yielding and "--lateral-resolution" in yld.sim.extra_args
    p_plain = write_ev_routes(FX, plain, 1000, 3900)
    p_yield = write_ev_routes(FX, yld, 1000, 3900)
    assert p_plain != p_yield  # separate cache entries
    assert "bluelight" not in p_plain.read_text()
    text = p_yield.read_text()
    assert text.count('key="has.bluelight.device" value="true"') == 2  # both EV vTypes
    # same insertion times in both variants (paired comparison across variants)
    times = [ln.split('depart="')[1] for ln in p_plain.read_text().splitlines() if "<vehicle" in ln]
    times_y = [ln.split('depart="')[1] for ln in text.splitlines() if "<vehicle" in ln]
    assert times == times_y


# --------------------------------------------------------------- evaluation
def _run(controller, seed, preempt, durations, arrived=True):
    t = np.arange(10.0)
    series = {tls: np.zeros(10) for tls in FX.agents.values()}
    return {
        "controller": controller, "preempt": preempt, "seed": seed, "scale": 1.0,
        "ev": [{"duration_s": d, "arrived": arrived} for d in durations],
        "non_ev": {"mean_travel_time_s": 100.0, "mean_waiting_time_s": 20.0},
        "times": t, "series": series, "activations": [], "releases": [], "events": [],
        "requests": [], "safety_violations": 0.0, "violations_by_rule": {},
        "drift_mismatches": 0.0, "reservices": 0, "spillback_blocks": 0,
    }  # fmt: skip


def test_gridlocked():
    assert not gridlocked(_run("a", 1, True, [100, 120]))
    assert gridlocked(_run("a", 1, True, [100, 3600], arrived=False))
    assert gridlocked(_run("a", 1, True, []))


def test_summary_pools_groups_and_counts_induced_gridlock(tmp_path):
    runs = []
    for c, pre_dur in (("p0", 50.0), ("p1", 70.0)):
        for seed in (1000, 1001):
            runs.append(_run(c, seed, False, [100.0]))
            runs.append(_run(c, seed, True, [pre_dur], arrived=not (c == "p1" and seed == 1001)))
    text = summarise(runs, FX, _cfg(), tmp_path, {"pool": ["p0", "p1"]})
    rows = {ln.split("|")[1].strip(): ln for ln in text.splitlines() if ln.startswith("| p")}
    assert set(rows) == {"p0", "p1", "pool"}
    assert "4 / 4" in rows["pool"]  # pooled EV counts: 2 policies x 2 seeds
    assert "0 / 1 (1)" in rows["p1"] and "0 / 1 (1)" in rows["pool"]
    assert "**40.0 %**" in rows["pool"]  # median of [50, 50, 70, 70] = 60 vs 100


def test_merge_shards_rejects_duplicates(tmp_path):
    import pickle

    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        with open(tmp_path / name / "runs.pkl", "wb") as fh:
            pickle.dump({"runs": [_run("p0", 1000, False, [1.0]), _run("p0", 1000, True, [1.0])],
                         "groups": {}}, fh)  # fmt: skip
    with pytest.raises(ValueError, match="duplicate"):
        merge_shards([tmp_path / "a", tmp_path / "b"], FX, _cfg(), tmp_path / "out")
    merge_shards([tmp_path / "a"], FX, _cfg(), tmp_path / "out")
    assert (tmp_path / "out" / "summary.md").exists()
