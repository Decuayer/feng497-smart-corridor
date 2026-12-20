"""Live twin measurements and measured performance (DRAFT ai/metrics, ADR 0011)."""

import asyncio
import json
import os
from pathlib import Path

os.environ["MQTT_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "false"
os.environ["AUTH_ENABLED"] = "true"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["AUTH_USERS"] = "admin:adminpw:admin;op:oppw:operator"

import pytest
from app import ai_control, config
from app.auth import User
from app.hub import Hub
from app.messages import build
from app.perf import Performance
from app.state import TrafficState
from app.ws import WSManager
from pydantic import ValidationError

P = config.MQTT_TOPIC_PREFIX
EXAMPLES = Path(__file__).resolve().parents[2] / "shared/contracts/schemas/v0.2/examples"


def metrics(t=2400.0, synthetic=True, **network):
    body = json.loads((EXAMPLES / "sim_metrics.example.json").read_text())["payload"]
    body["network"] |= network
    msg = build("sim_metrics", body, source="ai-bridge", sim_time_s=t, synthetic=synthetic)
    return json.dumps(msg).encode()


def feed(hub, *messages):
    async def go():
        for m in messages:
            await hub.handle(f"{P}/ai/metrics", m)

    asyncio.run(go())


def test_the_trail_follows_one_run():
    hub = Hub(TrafficState(), WSManager())
    feed(hub, metrics(100.0, vehicles=10), metrics(101.0, vehicles=12))
    assert [p["vehicles"] for p in hub.state.sim_trail] == [10, 12]
    assert hub.state.sim_metrics["network"]["vehicles"] == 12
    feed(hub, metrics(5.0, vehicles=3))  # the simulation started again
    assert [p["vehicles"] for p in hub.state.sim_trail] == [3]


def test_simulation_output_must_say_so():
    hub = Hub(TrafficState(), WSManager())
    feed(hub, metrics(synthetic=False))
    assert hub.state.sim_metrics is None and hub.state.rejected_count == 1


def test_nothing_is_reported_before_it_is_measured():
    v = Performance().view(5, 0, 0)
    assert v["backend"]["message_handling"] is None and v["backend"]["cpu_pct"] is None
    assert v["commands"] == {"bridge_to_backend": None, "backend_to_controller_ack": None}
    assert v["mqtt"]["broker"] is None


def test_performance_numbers_come_from_the_clock():
    now, cpu = [0.0], [0.0]
    p = Performance(clock=lambda: now[0], cpu=lambda: cpu[0])
    for _ in range(20):
        p.message("edge/queue", 0.002)
    p.forwarded("a")
    now[0], cpu[0] = 0.5, 1.0
    p.controller_answer("a")
    p.controller_answer("a")  # later reports repeat the id: counted once
    p.controller_answer("unknown")
    now[0] = 10.0
    p.tick()
    p.broker_value("$SYS/broker/clients/connected", b"7")
    p.broker_value("$SYS/broker/version", b"mosquitto 2")  # not used
    v = p.view(10, 0, 1)
    assert v["backend"]["message_handling"] == {"n": 20, "median_ms": 2.0, "p95_ms": 2.0}
    assert v["backend"]["cpu_pct"] == 10.0
    assert v["commands"]["backend_to_controller_ack"] == {
        "n": 1, "median_ms": 500.0, "p95_ms": 500.0,
    }  # fmt: skip
    assert v["mqtt"] == {"broker": {"clients": 7.0}, "topics_per_s": {"edge/queue": 2.0}}
    now[0] = 100.0  # older than the window
    assert p.view(100, 0, 1)["backend"]["message_handling"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"command": "set_controller", "controller": "max_pressure", "guard": True, "gate": False},
        {"command": "set_demand", "demand_pct": 130},
        {"command": "inject_incident", "link_id": "1557925054#2", "lane": 1, "duration_s": 600},
        {"command": "clear_incident"},
        {"command": "set_shadow", "enabled": True},
        {"command": "set_scenario", "scenario": "pm_peak_100"},
    ],
)
def test_new_commands_pass_the_contract(body):
    out = ai_control.payload(ai_control.ControlRequest(**body), User("op", "operator"))
    assert body.items() <= out.items() and out["requested_by"] == "op"


@pytest.mark.parametrize(
    "body",
    [
        {"command": "set_demand"},
        {"command": "set_demand", "demand_pct": 140},
        {"command": "inject_incident", "link_id": "1557925054#2", "lane": 1},
        {"command": "inject_incident", "link_id": "a b", "lane": 1, "duration_s": 600},
        {"command": "set_shadow"},
        {"command": "set_scenario", "scenario": "pm_peak_200"},
    ],
)
def test_incomplete_or_unsafe_commands_are_refused(body):
    with pytest.raises(ValidationError):
        ai_control.ControlRequest(**body)
