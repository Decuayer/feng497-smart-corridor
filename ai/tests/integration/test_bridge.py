"""ai-bridge on SUMO (izmir_twin_v2_offpeak), with the backend's part played by the test."""

import base64
import json

import pytest

from corridor_ai.bridge.messages import build
from corridor_ai.bridge.runner import Bridge
from corridor_ai.common.config import load_experiment_config
from corridor_ai.common.registry import load_fixture

pytestmark = pytest.mark.sumo
KEYS = {"ambulance-sim-01": bytes(32), "firetruck-sim-01": bytes(32)}


@pytest.fixture()
def bridge():
    made = []

    def make(policy="webster", **over):
        cfg = load_experiment_config(
            "ai/configs/emergency.yaml",
            overrides={
                "sim.warmup_s": 60,
                "sim.horizon_s": 700,
                "sim.write_tripinfo": False,
                "emergency.ev_count": 1,
                "emergency.ev_first_after_warmup_s": 30,
                "emergency.ev_last_before_end_s": 500,
                **over,
            },
        )
        b = Bridge(load_fixture("izmir_twin_v2_offpeak"), cfg, policy, KEYS)
        made.append(b)
        b.start(0)
        return b

    yield make
    for b in made:
        b.close()


def verify(request_id, raw):
    """What the backend does with a frame (the signature is checked in backend/tests)."""
    frame = json.loads(base64.b64decode(raw["frame"]))
    keys = ("request_id", "vehicle_id", "vehicle_type", "request_type", "priority")
    body = {k: frame[k] for k in keys} | {
        "channel": raw["channel"],
        "auth": {"verified": True, "method": "hmac_sha256", "verified_by": "backend"},
    }
    return build("emergency_request", body, correlation_id=request_id)


def run(b, seconds=10_000, answer=True):
    out = {"commands": [], "events": [], "frames": []}
    for _ in range(seconds):
        if b.sim.done:
            break
        o = b.step()
        for rid, raw in o.frames:
            build("v2i_emergency_raw", raw)
            out["frames"].append((rid, raw))
            if answer:
                b.emergency(verify(rid, raw))
        for body in o.commands:
            build("signal_command", body)
        for body in o.telemetry[:1]:
            build("queue_telemetry", body)
        for rid, body in o.events:
            build("system_log_event", body, correlation_id=rid)
        out["commands"] += o.commands
        out["events"] += [(rid, e["event_type"]) for rid, e in o.events]
    return out


def test_emergency_chain_and_safety(bridge):
    b = bridge()
    out = run(b)
    (trip,) = {rid for rid, _ in out["frames"]}
    preempting = [c for c in out["commands"] if c["mode"] == "preemption"]
    assert preempting and {c["emergency_request_id"] for c in preempting} == {trip}
    assert (trip, "preemption_started") in out["events"]
    assert any(c["mode"] == "adaptive" and c["issuer"] == "webster" for c in out["commands"])
    metrics = b.close()
    assert metrics["safety_violations"] == 0 and metrics["drift_mismatches"] == 0


def test_outside_request_gets_a_green_wave(bridge):
    """A transponder outside SUMO (hardware or integration/testbench/fake_v2i.py)."""
    b = bridge(**{"emergency.ev_count": 0})
    run(b, 30)
    rid = "0b7d3f52-1e44-4b8a-a1c9-5d2e7f9a1b30"
    body = {
        "request_id": rid,
        "vehicle_id": "ambulance-35-01",
        "vehicle_type": "ambulance",
        "request_type": "request",
        "priority": 1,
        "channel": "v2i_lora",
        "auth": {"verified": True, "method": "hmac_sha256", "verified_by": "backend"},
    }
    b.emergency(build("emergency_request", body, correlation_id=rid))
    out = run(b)
    assert not out["frames"]
    assert rid in {c.get("emergency_request_id") for c in out["commands"]}
    metrics = b.close()
    assert metrics["safety_violations"] == 0 and metrics["drift_mismatches"] == 0


def test_ambulance_on_demand(bridge):
    b = bridge(**{"emergency.ev_count": 0})
    run(b, 30)
    b.add_emergency()
    out = run(b)
    assert len({rid for rid, _ in out["frames"]}) == 1
    assert any(c["mode"] == "preemption" for c in out["commands"])


def test_without_a_verified_request_there_is_no_preemption(bridge):
    out = run(bridge(), answer=False)
    assert out["frames"] and all(c["mode"] == "adaptive" for c in out["commands"])


def test_link_loss_means_webster_and_silence(bridge):
    b = bridge()
    assert run(b, 60)["commands"]
    first_session = b.commands.session_id
    b.set_link(False)
    out = run(b, 60)
    assert not out["commands"] and b.controllers[0] is b.webster
    kinds = [e for _, e in out["events"]]
    assert {"link_lost", "fallback_webster_engaged"} <= set(kinds)
    b.set_link(True)
    assert run(b, 60)["commands"] and b.commands.session_id != first_session


def test_learned_policy_and_its_fallback(bridge, tmp_path):
    from corridor_ai.marl.agents.ppo import PPOAgent
    from corridor_ai.marl.env import CorridorParallelEnv

    cfg = load_experiment_config()
    env = CorridorParallelEnv(load_fixture("izmir_twin_v2_offpeak"), cfg)
    agent = PPOAgent(env.obs_dim, env.k_max + 1, cfg.ppo)  # untrained
    path = tmp_path / "policy.pt"
    agent.save(path, {"fixture": "izmir_twin_v2_offpeak"})

    b = bridge(str(path))
    out = run(b, 120)
    assert {c["issuer"] for c in out["commands"]} == {"marl_ppo"}

    b.policy._choose = lambda _obs, masks: [99] * len(masks)  # a diverged policy
    out = run(b, 120)
    assert "anomaly_detected" in [e for _, e in out["events"]]
    issued = {(c["issuer"], c["mode"]) for c in out["commands"]}
    assert ("webster", "fallback_webster") in issued
    assert "marl_ppo" not in {issuer for issuer, _ in issued}  # emergencies keep their priority
    assert b.close()["safety_violations"] == 0


def test_checkpoint_of_another_shape_is_refused(bridge, tmp_path):
    from corridor_ai.marl.agents.ppo import PPOAgent

    path = tmp_path / "other.pt"
    PPOAgent(7, 3, load_experiment_config().ppo).save(path, {"fixture": "toy_corridor"})
    with pytest.raises(ValueError, match="toy_corridor"):
        bridge(str(path))
