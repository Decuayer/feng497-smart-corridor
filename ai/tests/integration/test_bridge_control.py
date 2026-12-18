"""Runtime control of the bridge (DRAFT ai/control, ADR 0009) on the twin, under load."""

import uuid

import pytest

from corridor_ai.bridge.messages import build
from corridor_ai.bridge.runner import Bridge
from corridor_ai.bridge.runtime import Runtime
from corridor_ai.common.config import load_experiment_config
from corridor_ai.common.registry import load_fixture

pytestmark = pytest.mark.sumo
FIXTURE = "izmir_twin_v1"


def config(**over):
    return load_experiment_config(
        "ai/configs/emergency.yaml",
        overrides={"sim.warmup_s": 60, "sim.horizon_s": 900, "sim.write_tripinfo": False,
                   "sim.demand_scale": 1.3, "emergency.ev_count": 0, **over},
    )  # fmt: skip


@pytest.fixture()
def untrained_dqn(tmp_path):
    from corridor_ai.marl.agents.dqn import DQNAgent
    from corridor_ai.marl.env import CorridorParallelEnv

    cfg = config()
    env = CorridorParallelEnv(load_fixture(FIXTURE), cfg)
    path = tmp_path / "dqn.pt"
    DQNAgent(env.obs_dim, env.k_max + 1, cfg.dqn).save(path, {"fixture": FIXTURE})
    env.close() if hasattr(env, "close") else None
    return str(path)


def command(name, **kw):
    return {"command_id": str(uuid.uuid4()), "command": name, "requested_by": "op",
            "role": "operator", **kw}  # fmt: skip


def run(b, seconds):
    switches, issuers = [], set()
    for _ in range(seconds):
        moving = any(b.sim.machines[t].in_transition for t in b.agent_tls.values())
        o = b.step()
        if b.switched:
            # the switch happens only at a phase boundary: no light was in yellow or all-red
            assert not moving
            switches.append(b.switched)
        for body in o.commands:
            build("signal_command", body)
            issuers.add(body["issuer"])
        for rid, body in o.events:
            build("system_log_event", body, correlation_id=rid)
    return switches, issuers


def test_controller_switches_under_load_keep_every_safety_rule(untrained_dqn):
    b = Bridge(load_fixture(FIXTURE), config(), "webster", checkpoints={"dqn": untrained_dqn})
    rt = Runtime(FIXTURE)
    b.start(0)
    try:
        _, issuers = run(b, 120)
        assert issuers == {"webster"}
        for name, issuer in (("fixed_time", "fixed_time"), ("dqn", "marl_dqn"),
                             ("webster", "webster")):  # fmt: skip
            ack = rt.apply(b, command("set_controller", controller=name))
            assert ack["result"] == "pending"
            switches, issuers = run(b, 150)
            rt.switched(switches[-1])
            assert switches == [name] and issuer in issuers
            assert rt.last_command["result"] == "applied"
            assert rt.payload(b)["controller"] == name
        stats = b.close()
        assert stats["safety_violations"] == 0
    finally:
        b.close()


def test_missing_checkpoint_falls_back_to_webster_with_an_event():
    b = Bridge(load_fixture(FIXTURE), config(), "fixed_time")
    rt = Runtime(FIXTURE)
    b.start(0)
    try:
        run(b, 30)
        ack = rt.apply(b, command("set_controller", controller="ippo"))
        assert ack["result"] == "rejected" and "IPPO" in ack["reason"]
        o = b.step()
        assert "fallback_webster_engaged" in [e["event_type"] for _, e in o.events]
        switches, issuers = run(b, 120)
        assert "webster" in switches + [b.active] and "marl_ppo" not in issuers
        assert "Webster" in rt.payload(b)["notice"]
    finally:
        b.close()


def test_operator_dispatch_scenario_speed_and_reset():
    b = Bridge(load_fixture(FIXTURE), config(), "webster")
    rt = Runtime(FIXTURE)
    b.start(0)
    try:
        ack = rt.apply(b, command("dispatch_emergency", route_id="corridor",
                                  vehicle_type="ambulance"))  # fmt: skip
        assert ack["result"] == "applied" and "simulation" in ack["reason"]
        assert rt.apply(b, command("dispatch_emergency", route_id="elsewhere",
                                   vehicle_type="ambulance"))["result"] == "rejected"  # fmt: skip
        assert rt.apply(b, command("set_speed", speed=4))["result"] == "applied"
        assert rt.speed == 4
        assert rt.apply(b, command("set_scenario", scenario="am_peak"))["result"] == "applied"
        assert rt.restart and rt.fixture == "izmir_twin_v1_am_peak"
        p = rt.payload(b, b.sim.time_s)
        assert p["scenario"] == "am_peak" and p["demand_source"] == "izum_profile"
        build("device_status", {"device_id": "ai-bridge", "status": "online", "runtime": p})
        bad = rt.apply(b, command("set_scenario", scenario="camera_calibrated_nothing"))
        assert bad["result"] == "rejected"
    finally:
        b.close()


def test_start_with_a_missing_checkpoint_runs_webster_with_a_notice(tmp_path):
    missing = str(tmp_path / "nothing.pt")
    b = Bridge(load_fixture(FIXTURE), config(), "dqn", checkpoints={"dqn": missing})
    b.start(0)
    try:
        assert b.active == "webster" and "DQN not available" in b.notice
        _, issuers = run(b, 60)
        assert issuers == {"webster"}
    finally:
        b.close()
