"""Runtime control of the bridge (DRAFT ai/control, ADR 0009) on the twin, under load."""

import uuid

import pytest

from corridor_ai.bridge.messages import build
from corridor_ai.bridge.runner import Bridge
from corridor_ai.bridge.runtime import Runtime
from corridor_ai.common.config import load_experiment_config
from corridor_ai.common.registry import load_fixture

pytestmark = pytest.mark.sumo
FIXTURE = "izmir_twin_v2_offpeak"


def config(**over):
    return load_experiment_config(
        "ai/configs/emergency.yaml",
        overrides={"sim.warmup_s": 60, "sim.horizon_s": 900, "sim.write_tripinfo": False,
                   "emergency.ev_count": 0, **over},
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
        moving = {t: m.phase for t, m in b.sim.machines.items() if m.in_transition}
        o = b.step()
        if b.switched:
            # a light in yellow or all-red keeps the phase it was changing to
            assert all(b.sim.machines[t].phase == k for t, k in moving.items())
            switches.append(b.switched)
        for body in o.commands:
            build("signal_command", body)
            issuers.add(body["issuer"])
        for rid, body in o.events:
            build("system_log_event", body, correlation_id=rid)
    return switches, issuers


def test_controller_switches_under_load_keep_every_safety_rule(untrained_dqn):
    b = Bridge(load_fixture(FIXTURE), config(), "webster", checkpoints={"dqn": untrained_dqn})
    b.demand_pct = 130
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
        assert rt.restart and rt.fixture == "izmir_twin_v2_am_peak_100"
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


def test_live_twin_adds_simulated_vehicles_and_signals_stay_safe():
    """Live twin (ADR 0008): a camera bin above the profile puts extra vehicles into SUMO; the
    signals still come only from the controllers within the limits (checked by run())."""
    from datetime import UTC, datetime

    from corridor_ai.bridge import live_demand as L

    now = datetime.now(UTC).timestamp()
    start = datetime.fromtimestamp(now - 360, UTC).isoformat()
    bins = [{"bin_start": start, "window_s": 300, "lanes": [
        {"lane_id": "north_east_1", "flow_veh_h": 900.0},
        {"lane_id": "north_east_2", "flow_veh_h": 900.0},
    ]}]  # fmt: skip
    b = Bridge(load_fixture(FIXTURE), config(**{"sim.demand_scale": 1.0}), "webster", {})
    b.start(7)
    try:
        lanes = L.lane_edges()
        live = L.LiveDemand(lambda: bins, L.read_flows(b.fixture.demand["path"], {"1304275014"}),
                            lanes)  # fmt: skip
        assert live.flows, "the base scenario has flows over Talatpasa inbound"
        live.refresh()
        assert live.online and live.targets == {"1304275014": 1800.0}
        for _ in range(120):
            live.step(b.sim.api, b.sim.time_s)
            _, issuers = run(b, 1)
            assert issuers <= {"webster", "fixed_time"}
        assert live.inserted > 20  # vehicle.add raises if SUMO refuses a vehicle
    finally:
        b.close()


def test_every_strategy_of_the_study_runs_live_without_a_violation():
    """Switched under load on every light of the network, with the spillback guard."""
    b = Bridge(load_fixture(FIXTURE), config(**{"env.control_mode": "network"}), "fixed_time")
    rt = Runtime(FIXTURE)
    b.start(0)
    try:
        for name in ("optimised_fixed", "actuated", "max_pressure"):
            ack = rt.apply(b, command("set_controller", controller=name, guard=True))
            assert ack["result"] == "pending"
            switches, issuers = run(b, 100)
            assert switches == [name] and name in issuers
            assert (rt.payload(b)["controller"], rt.payload(b)["guard"]) == (name, True)
        stats = b.close()
        assert stats["safety_violations"] == 0 and stats["drift_mismatches"] == 0
    finally:
        b.close()


def test_incident_blocks_a_lane_and_clears_by_itself():
    b = Bridge(load_fixture(FIXTURE), config(), "fixed_time")
    rt = Runtime(FIXTURE)
    b.start(0)
    first = b.metrics_payload()["network"]  # before the first step: the real state, no zeros
    assert first["vehicles"] > 0 and first["production_veh_km_h"] > 0
    try:
        bad = rt.apply(b, command("inject_incident", link_id="1557925054#2", lane=7, duration_s=60))
        assert bad["result"] == "rejected" and "lanes" in bad["reason"]
        assert rt.apply(b, command("clear_incident"))["result"] == "rejected"
        ok = rt.apply(b, command("inject_incident", link_id="1557925054#2", lane=1, duration_s=60))
        assert ok["result"] == "applied" and "Cumhuriyet" in ok["reason"]
        run(b, 30)
        car = b.actions.incident.vehicle
        assert b.sim.api.vehicle.isStopped(car)
        body = b.metrics_payload()
        assert body["incident"]["link_id"] == "1557925054#2"
        assert "incident" in {a["kind"] for a in body["alerts"]}
        build("sim_metrics", body, sim_time_s=b.sim.time_s)
        run(b, 80)
        assert b.actions.incident is None and car not in b.sim.api.vehicle.getIDList()
        rt.apply(b, command("inject_incident", link_id="1557925054#2", lane=1, duration_s=3600))
        run(b, 20)
        assert rt.apply(b, command("clear_incident"))["result"] == "applied"
        run(b, 2)
        assert b.actions.incident is None
    finally:
        b.close()


def test_shadow_runs_in_lock_step_and_sees_the_same_traffic():
    """With the same plans in both runs, demand changes and an incident, every total is equal."""
    b = Bridge(load_fixture(FIXTURE), config(**{"env.control_mode": "network"}), "fixed_time")
    b.shadow_on = True
    b.start(3)
    try:
        b.set_demand(130)
        b.inject_incident("1557925054#2", 1, 60)
        for k in range(200):
            b.step()
            assert b.shadow.time_s == b.sim.time_s
            if k % 50 == 49:
                live = b.metrics.totals.payload()
                assert {x: b.shadow.latest[x] for x in live} == live
        assert live["total_delay_veh_h"] > 0 and live["vehicles"] > 100
        build("sim_metrics", b.metrics_payload(), sim_time_s=b.sim.time_s)
        b.shadow.process.terminate()  # a crash of the extra run must not stop the live one
        b.shadow.process.join(5)
        b.step()
        b.step()
        assert b.shadow is None and "live simulation goes on" in b.notice
    finally:
        b.close()


def test_a_switch_restarts_the_totals_in_both_runs():
    """The new strategy must not be credited with what the one before it saved."""
    b = Bridge(load_fixture(FIXTURE), config(**{"env.control_mode": "network"}), "fixed_time")
    b.shadow_on = True
    b.start(3)
    try:
        run(b, 100)
        before = b.metrics_payload()
        assert before["network"]["elapsed_s"] == 100 and before["shadow"]["total_delay_veh_h"] > 0.1
        assert b.request_controller("webster")[0] == "pending"
        b.step()
        after = b.metrics_payload()
        assert after["network"]["elapsed_s"] == 1
        for side in ("network", "shadow"):
            assert after[side]["total_delay_veh_h"] == 0 and after[side]["co2_kg"] == 0
            assert after[side]["throughput_veh_h"] > 0  # a sliding window, not a total
        run(b, 60)
        assert b.metrics_payload()["shadow"]["total_delay_veh_h"] > 0
    finally:
        b.close()


def test_live_delay_equals_the_kpi_of_the_evaluation(tmp_path):
    """The 5-second samples of the dashboard against SUMO's own trip records."""
    from corridor_ai.bridge.live_metrics import Totals
    from corridor_ai.congestion import kpi as K
    from corridor_ai.control.fixed_time import fixed_time_controller
    from corridor_ai.control.topology import load_topology
    from corridor_ai.sim.core import CorridorSim

    cfg = config(**{"sim.write_tripinfo": True})
    fixture = load_fixture("izmir_twin_v2_pm_peak_100")
    sim = CorridorSim(fixture, cfg, seed=1, output_dir=tmp_path)
    kpi = K.KpiCollector(load_topology(str(fixture.net)), 300)
    sim.second_hooks.append(kpi)
    sim.start()
    plans = fixed_time_controller(sim.models, cfg.limits)
    sim.run_controllers([plans], 300)
    totals = Totals(sim)
    sim.second_hooks.append(lambda s: int(s.time_s) % 5 == 0 and totals.sample(s))
    sim.run_controllers([plans], 600)
    sim.close()
    exact = K.time_lost_after(sim.tripinfo_path, 300, kpi.loss_at_warmup_s) + kpi.pending_veh_s
    assert exact > 10_000
    assert totals.delay_s == pytest.approx(exact, rel=0.02)
