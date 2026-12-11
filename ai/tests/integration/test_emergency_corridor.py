"""Emergency corridor in SUMO: preemption, safe handback, logs and commands."""

from __future__ import annotations

import json

import numpy as np
import pytest

from corridor_ai.common.config import load_experiment_config
from corridor_ai.common.contracts import validate
from corridor_ai.common.registry import load_fixture
from corridor_ai.emergency.evaluate import run_fixed_time
from corridor_ai.emergency.intake import build_request_message, new_request_id
from corridor_ai.emergency.preemption import PreemptionManager
from corridor_ai.marl.env import CorridorParallelEnv
from corridor_ai.sim.core import CorridorSim

pytestmark = pytest.mark.sumo


def _cfg(**over):
    return load_experiment_config(
        "ai/configs/emergency.yaml",
        overrides={
            "sim.horizon_s": 1500,
            "emergency.ev_count": 3,
            "emergency.ev_last_before_end_s": 600,
            **over,
        },
    )


@pytest.mark.parametrize("fixture", ["toy_corridor", "osm_corridor", "osm_corridor_v1"])
def test_preemption_speeds_up_evs_and_stays_safe(fixture, tmp_path):
    cfg = _cfg()
    fx = load_fixture(fixture)
    base = run_fixed_time(fx, cfg, 2002, 1.0, False, tmp_path / "b")
    log = tmp_path / "p" / "commands.jsonl"
    pre = run_fixed_time(fx, cfg, 2002, 1.0, True, tmp_path / "p", command_log=log)
    for r in (base, pre):
        assert r["safety_violations"] == 0 and r["drift_mismatches"] == 0
        assert len(r["ev"]) == 3 and all(e["arrived"] for e in r["ev"])
    assert np.mean([e["duration_s"] for e in pre["ev"]]) < np.mean(
        [e["duration_s"] for e in base["ev"]]
    )
    assert pre["activations"] and len(pre["releases"]) == len(pre["activations"])
    assert {a["intersection_id"] for a in pre["activations"]} == set(
        fx.agents
    )  # all six pre-cleared
    assert max(a["lookahead_rank"] for a in pre["activations"]) <= cfg.emergency.lookahead
    assert not base["activations"]  # baseline only observes
    # logs and commands are contract-valid
    kinds = {e["event_type"] for e in pre["events"]}
    assert {"emergency_request_received", "preemption_started", "preemption_ended"} <= kinds
    for e in pre["events"]:
        validate("system_log_event", e)
    for m in pre["requests"]:
        validate("emergency_request", m)
    cmds = [json.loads(x) for x in log.read_text().splitlines()]
    modes = {c["mode"] for c in cmds}
    assert "preemption" in modes and "recovery" in modes
    for c in cmds:
        validate("signal_command", c)
        if c["mode"] == "preemption":
            assert c["issuer"] == "emergency_preemption" and "emergency_request_id" in c


def test_marl_env_handback_and_masks(tmp_path):
    cfg = _cfg()
    env = CorridorParallelEnv(
        load_fixture("toy_corridor"), cfg, output_dir=tmp_path, ev_scenario=True, preempt=True
    )
    rng = np.random.default_rng(0)
    obs, infos = env.reset(seed=2003)
    saw_preempted = False
    while env.agents:
        for a in env.agents:
            if infos[a].get("preempted"):
                saw_preempted = True
                assert infos[a]["action_mask"].tolist() == [True] + [False] * env.k_max
        acts = {a: int(rng.choice(np.flatnonzero(infos[a]["action_mask"]))) for a in env.agents}
        obs, _, _, _, infos = env.step(acts)
    ep = env.last_episode_metrics
    assert saw_preempted and ep["preemptions"] > 0
    assert (
        ep["safety_violations"] == 0 and ep["drift_mismatches"] == 0 and ep["illegal_actions"] == 0
    )


def test_external_message_is_tracked_and_unverified_rejected(tmp_path):
    cfg = _cfg(**{"emergency.ev_count": 0})
    fx = load_fixture("toy_corridor")
    sim = CorridorSim(fx, cfg, seed=5, output_dir=tmp_path)
    sim.start()
    try:
        man = PreemptionManager(fx, cfg, enabled=True)
        sim.second_hooks.append(man.update)
        sim.run_controllers([], 400)
        # pick an ordinary eastbound vehicle and announce it as a verified V2I emergency request
        vid = next(
            v for v in sim.api.vehicle.getIDList() if sim.api.vehicle.getRoute(v)[-1] == "J6_E"
        )
        msg = build_request_message(
            new_request_id(), "amb-77", "ambulance", "request", sim.time_s, [], sumo_vehicle_id=vid
        )
        msg.update(source="v2i_lora", auth={"verified": True, "method": "hmac_sha256"})
        bad = dict(
            msg, request_id=new_request_id(), auth={"verified": False, "method": "hmac_sha256"}
        )
        assert man.submit_message(msg, sim) and vid in man.evs
        assert not man.submit_message(bad, sim) and man.rejected
        sim.run_controllers([], 5)
        assert man.evs[vid].targets
    finally:
        sim.close()


def test_hold_budget_releases_and_stays_safe(tmp_path):
    """A tiny hold budget forces hold_timeout releases; EVs still arrive and limits hold."""
    cfg = _cfg(**{"emergency.max_hold_s": 12})
    fx = load_fixture("toy_corridor")
    r = run_fixed_time(fx, cfg, 2002, 1.5, True, tmp_path)
    reasons = {x["reason"] for x in r["releases"]}
    assert "hold_timeout" in reasons
    assert all(x["duration_s"] <= 12 + 1 for x in r["releases"] if x["reason"] == "hold_timeout")
    assert r["safety_violations"] == 0 and r["drift_mismatches"] == 0
    assert all(e["arrived"] for e in r["ev"])


def test_dqn_policy_and_yield_variant_stay_safe(tmp_path):
    """302 rerun paths: DQN as base controller, and the drivers-yield (bluelight) variant."""
    import torch

    from corridor_ai.emergency.evaluate import run_policy
    from corridor_ai.marl.agents.dqn import DQNAgent

    fx = load_fixture("toy_corridor")
    cfg = load_experiment_config(
        "ai/configs/emergency.yaml",
        "ai/configs/emergency_yield.yaml",
        overrides={"sim.horizon_s": 900, "emergency.ev_count": 2,
                   "emergency.ev_last_before_end_s": 400},
    )  # fmt: skip
    env = CorridorParallelEnv(fx, cfg)
    torch.manual_seed(0)
    agent = DQNAgent(env.obs_dim, env.k_max + 1, cfg.dqn)
    env.close()
    ckpt = tmp_path / "dqn.pt"
    agent.save(ckpt)
    r = run_policy(fx, cfg, ckpt, 2003, 1.0, True, tmp_path / "out", label="dqn_test")
    assert r["controller"] == "dqn_test"
    assert r["safety_violations"] == 0 and r["drift_mismatches"] == 0
    assert len(r["ev"]) == 2


@pytest.mark.parametrize("mode", ["corridor", "network"])
def test_green_wave_uses_every_controlled_light_on_the_ev_route(mode, tmp_path):
    """Larger control modes: the EV pre-clears lights beyond the six; contract messages
    still carry only the six contract ids, and everything stays safe."""
    cfg = _cfg(**{"env.control_mode": mode})
    fx = load_fixture("osm_corridor_v1")
    pre = run_fixed_time(fx, cfg, 2002, 1.0, True, tmp_path / "p")
    assert pre["safety_violations"] == 0 and pre["drift_mismatches"] == 0
    assert all(e["arrived"] for e in pre["ev"])
    pre_cleared = {a["tls_id"] for a in pre["activations"]}
    assert set(fx.agents.values()) <= pre_cleared
    assert len(pre_cleared) > len(fx.agents)  # also lights outside the six
    for e in pre["events"]:
        validate("system_log_event", e)
    for m in pre["requests"]:
        validate("emergency_request", m)


@pytest.mark.parametrize("mode", ["corridor", "network"])
def test_env_larger_modes_zero_drift(mode, tmp_path):
    cfg = load_experiment_config(overrides={"sim.horizon_s": 600, "env.control_mode": mode})
    env = CorridorParallelEnv(load_fixture("osm_corridor_v1"), cfg, output_dir=tmp_path)
    assert len(env.possible_agents) == {"corridor": 12, "network": 24}[mode]
    rng = np.random.default_rng(0)
    _, infos = env.reset(seed=3)
    while env.agents:
        acts = {a: int(rng.choice(np.flatnonzero(infos[a]["action_mask"]))) for a in env.agents}
        _, _, _, _, infos = env.step(acts)
    ep = env.last_episode_metrics
    assert ep["drift_mismatches"] == 0 and ep["safety_violations"] == 0
    assert ep["illegal_actions"] == 0


def test_webster_base_runs_its_own_plan(tmp_path, monkeypatch):
    """302 on v1: Webster as base controller. Its baseline run must be the plain Webster run
    (marl/evaluate.py): the fixed-time background may not shorten Webster's greens."""
    from corridor_ai.emergency import evaluate as ev
    from corridor_ai.marl.evaluate import run_plan_controller

    # a short calibration is enough here
    from_config = ev.WebsterParams(calibration_duration_s=600)
    monkeypatch.setattr(ev.WebsterParams, "from_config", classmethod(lambda cls: from_config))
    fx = load_fixture("osm_corridor_v1")
    cfg = _cfg(**{"emergency.ev_count": 0, "sim.horizon_s": 900})
    ev._webster_flows.cache_clear()
    base = ev.run_plan(fx, cfg, "webster", 2002, 1.0, False, tmp_path / "b")
    plain = run_plan_controller(fx, cfg, "webster", 2002, 1.0, tmp_path / "plain")
    for k in ("trips", "mean_travel_time_s", "mean_waiting_time_s"):
        assert base["non_ev"][k] == pytest.approx(plain[k])
    fixed = run_fixed_time(fx, cfg, 2002, 1.0, False, tmp_path / "f")
    assert fixed["non_ev"]["mean_waiting_time_s"] != pytest.approx(plain["mean_waiting_time_s"])


def test_webster_preemption_commands_are_contract_valid(tmp_path, monkeypatch):
    from corridor_ai.emergency import evaluate as ev

    monkeypatch.setattr(ev, "measure_lane_flows", lambda *a: {})  # equal splits are enough here
    ev._webster_flows.cache_clear()
    log = tmp_path / "commands.jsonl"
    r = ev.run_plan(load_fixture("osm_corridor_v1"), _cfg(), "webster", 2002, 1.0, True,
                    tmp_path / "p", log)  # fmt: skip
    ev._webster_flows.cache_clear()
    assert r["activations"] and r["safety_violations"] == 0 and r["drift_mismatches"] == 0
    cmds = [json.loads(x) for x in log.read_text().splitlines()]
    assert {"adaptive", "preemption", "recovery"} <= {c["mode"] for c in cmds}
    assert {c["issuer"] for c in cmds} == {"webster", "emergency_preemption"}
    for c in cmds:
        validate("signal_command", c)


def test_six_light_policy_with_corridor_green_wave(tmp_path):
    """A policy trained on the six lights keeps them while the green wave uses all 11 lights on
    the route. Releases outside the six have a queue series, so recovery can be measured."""
    import torch

    from corridor_ai.emergency.evaluate import run_policy
    from corridor_ai.emergency.recovery import recoveries
    from corridor_ai.marl.agents.dqn import DQNAgent

    fx = load_fixture("osm_corridor_v1")
    cfg = _cfg(**{"emergency.preempt_lights": "corridor", "emergency.ev_count": 2})
    env = CorridorParallelEnv(fx, cfg)
    assert len(env.possible_agents) == 6 and env.obs_dim == 24
    torch.manual_seed(0)
    agent = DQNAgent(env.obs_dim, env.k_max + 1, cfg.dqn)
    env.close()
    agent.save(tmp_path / "dqn.pt")
    base, pre = (
        run_policy(fx, cfg, tmp_path / "dqn.pt", 2002, 1.0, p, tmp_path / str(p), label="dqn")
        for p in (False, True)
    )
    for r in (base, pre):
        assert r["safety_violations"] == 0 and r["drift_mismatches"] == 0
    assert len({a["tls_id"] for a in pre["activations"]}) > 6
    rec = recoveries(pre["times"], pre["series"], base["series"], pre["releases"],
                     pre["activations"], cfg.emergency)  # fmt: skip
    assert {r["intersection_id"] for r in rec} - set(fx.agents)
