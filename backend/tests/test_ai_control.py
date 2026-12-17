"""Runtime control of the AI and its simulation (DRAFT ai/control, ADR 0009)."""

import asyncio
import json
import os

# Must be set before the app is imported (as in test_api.py).
os.environ["MQTT_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "false"
os.environ["AUTH_ENABLED"] = "true"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["AUTH_USERS"] = "admin:adminpw:admin;op:oppw:operator"

import pytest
from app import ai_control, auth, config
from app.contracts.models import AiControl
from app.hub import Hub
from app.main import app, hub, state
from app.messages import build
from app.state import TrafficState
from app.ws import WSManager
from fastapi.testclient import TestClient

P = config.MQTT_TOPIC_PREFIX


class Publisher:
    def __init__(self):
        self.sent = []

    async def publish(self, topic, msg, qos=1, retain=False):
        self.sent.append((topic, msg))
        return True


class Recorder(WSManager):
    def __init__(self):
        super().__init__()
        self.sent = []

    async def broadcast(self, event_type, data):
        self.sent.append((event_type, json.loads(json.dumps(data))))


@pytest.fixture()
def client(monkeypatch):
    auth.reset_rate_limits()
    pub = Publisher()
    monkeypatch.setattr(hub, "publisher", pub)
    monkeypatch.setattr(state, "mqtt_connected", True)
    monkeypatch.setattr(ai_control, "limiter", ai_control.RateLimiter(5))
    with TestClient(app) as c:
        c.pub = pub
        yield c


def headers(c, user="op", pw="oppw"):
    r = c.post("/api/v1/auth/login", json={"username": user, "password": pw})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_operator_command_is_validated_audited_and_published(client):
    h = headers(client)
    r = client.post(
        "/api/v1/ai/control", json={"command": "set_controller", "controller": "dqn"}, headers=h
    )
    assert r.status_code == 202, r.text
    topic, msg = client.pub.sent[-1]
    assert topic == "ai/control" and msg["type"] == "ai_control" and msg["source"] == "backend"
    body = AiControl.model_validate(msg["payload"])
    assert body.controller == "dqn" and body.requested_by == "op"
    assert str(body.command_id) == r.json()["command_id"] == msg["correlation_id"]
    audit = [t for t, m in client.pub.sent if t == "logs/backend"]
    assert audit, "every command is audited in the event log"


def test_emergency_dispatch_defaults_to_the_corridor_route(client):
    r = client.post(
        "/api/v1/ai/control",
        headers=headers(client),
        json={"command": "dispatch_emergency", "vehicle_type": "fire_truck"},
    )
    assert r.status_code == 202
    assert client.pub.sent[-1][1]["payload"]["route_id"] == "corridor"


@pytest.mark.parametrize(
    "body",
    [
        {"command": "set_controller"},
        {"command": "set_controller", "controller": "random"},
        {"command": "set_speed", "speed": 9},
        {"command": "set_speed", "speed": 0},
        {"command": "set_scenario", "scenario": "../etc"},
        {"command": "dispatch_emergency"},
        {"command": "self_destruct"},
        {"command": "reset", "extra": 1},
    ],
)
def test_bad_commands_are_rejected_and_not_published(client, body):
    r = client.post("/api/v1/ai/control", json=body, headers=headers(client))
    assert r.status_code == 422
    assert not [t for t, _ in client.pub.sent if t == "ai/control"]


def test_only_operators_and_admins_may_control(client):
    assert client.post("/api/v1/ai/control", json={"command": "reset"}).status_code == 401
    token, _ = auth.create_token(auth.User("visitor", "viewer"))
    r = client.post(
        "/api/v1/ai/control",
        json={"command": "reset"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403
    admin = headers(client, "admin", "adminpw")
    assert (
        client.post("/api/v1/ai/control", json={"command": "reset"}, headers=admin).status_code
        == 202
    )


def test_commands_are_rate_limited_per_user(client):
    h = headers(client)
    codes = [
        client.post(
            "/api/v1/ai/control", json={"command": "set_speed", "speed": 2}, headers=h
        ).status_code
        for _ in range(7)
    ]
    assert codes[:5] == [202] * 5 and codes[5:] == [429, 429]
    admin = headers(client, "admin", "adminpw")
    assert (
        client.post("/api/v1/ai/control", json={"command": "reset"}, headers=admin).status_code
        == 202
    )


def test_no_broker_no_command(client, monkeypatch):
    monkeypatch.setattr(state, "mqtt_connected", False)
    r = client.post("/api/v1/ai/control", json={"command": "reset"}, headers=headers(client))
    assert r.status_code == 503


def status_msg(runtime):
    return build(
        "device_status",
        {"device_id": "ai-bridge", "status": "online", "reason": "heartbeat", "runtime": runtime},
        source="ai-bridge",
        synthetic=True,
    )


def test_bridge_runtime_is_shown_and_its_answer_audited():
    ws, pub = Recorder(), Publisher()
    h = Hub(TrafficState(), ws, pub, v2i_keys={})
    rt = {
        "controller": "webster",
        "controller_pending": "dqn",
        "scenario": "base",
        "fixture": "izmir_twin_v1",
        "demand_source": "izum_profile",
        "speed": 1,
        "last_command": {
            "command_id": "0b7e5d4a-8a3c-4a3f-9f0e-2c6d1b9e7a11",
            "command": "set_controller",
            "result": "pending",
        },
    }
    feed = lambda m: asyncio.run(h.handle(f"{P}/ai/status", json.dumps(m).encode()))  # noqa: E731
    feed(status_msg(rt))
    assert h.state.ai_runtime["controller_pending"] == "dqn"
    assert [e for e, _ in ws.sent] == ["ai_runtime"]  # pending: shown, not yet audited
    done = {
        **rt,
        "controller": "dqn",
        "controller_pending": None,
        "last_command": {**rt["last_command"], "result": "applied"},
    }
    feed(status_msg({k: v for k, v in done.items() if v is not None}))
    feed(status_msg({k: v for k, v in done.items() if v is not None}))  # heartbeat: no news
    logs = [d for e, d in ws.sent if e == "log"]
    assert len(logs) == 1 and logs[0]["event_type"] == "operator_command"
    assert h.state.ai_runtime["controller"] == "dqn"


def test_ai_control_never_reaches_the_controllers(client):
    """The command goes to the AI bridge only; nothing is sent on control/... ."""
    h = headers(client)
    for body in (
        {"command": "set_controller", "controller": "ippo"},
        {"command": "reset"},
        {"command": "dispatch_emergency", "vehicle_type": "ambulance"},
    ):
        client.post("/api/v1/ai/control", json=body, headers=h)
    assert not [t for t, _ in client.pub.sent if t.startswith("control/")]
