"""Simulator messages against the real backend hub."""

import asyncio
import json
import uuid

import pytest
from app.hub import Hub
from app.state import TrafficState
from app.ws import WSManager
from testbench.contracts import build, parse, pilots
from testbench.fake_esp32 import Device, Fault
from testbench.fake_v2i import ATTACKS, Transponder, attack, read_keys
from testbench.link import environment

KEYS = read_keys(f"ambulance-sim-01:{'a1' * 32};firetruck-sim-01:{'b2' * 32}")
LIGHTS = pilots()
PREFIX = "izmir/corridor/v1/"


class Broker:
    """Stands in for the broker between the hub and one device."""

    def __init__(self, hub=None):
        self.hub, self.inbox, self.sent = hub, [], []
        self.connected, self.connections = True, 1

    def messages(self):
        out, self.inbox = self.inbox, []
        return out

    def send(self, topic, msg, retain=False):
        self.sent.append((topic, msg))
        if self.hub:
            asyncio.run(self.hub.handle(PREFIX + topic, json.dumps(msg).encode()))

    async def publish(self, topic, msg, qos=1, retain=False):  # from the hub
        if topic.startswith("control/"):
            self.inbox.append((topic, json.dumps(msg).encode()))
        return True


@pytest.fixture()
def hub():
    return Hub(TrafficState(), WSManager(), v2i_keys=KEYS)


def backend_status(status="online"):
    msg = build("device_status", {"device_id": "backend", "status": status}, "backend")
    return "backend/status", json.dumps(msg).encode()


def device(hub=None, iid="lozan", faults=()):
    d = Device(LIGHTS[iid], 0.0, 0.0, faults)
    d.link = Broker(hub)
    if hub:
        hub.publisher = d.link
    return d


def run(d, start, seconds, heartbeat=True):
    for i in range(round(seconds * 20)):
        t = start + i / 20
        if heartbeat and i % 200 == 0:
            d.link.inbox.append(backend_status())
        d.step(t, t)
    return start + seconds


# ---- controller ----------------------------------------------------------------------------
def command(phase, sequence, corr=None):
    body = {
        "command_id": str(uuid.uuid4()),
        "intersection_id": "lozan",
        "session_id": "a1b2c3d4-0000-4000-8000-00000000000a",
        "sequence": sequence,
        "issuer": "webster",
        "mode": "adaptive",
        "target_phase": {"phase_id": phase, "green_duration_s": 20},
        "transition": {"yellow_s": 3, "all_red_s": 1},
        "valid_for_ms": 15_000,
    }
    return build("signal_command", body, "ai-bridge", corr)


def test_command_goes_through_the_gateway_and_the_report_comes_back(hub):
    d = device(hub)
    t = run(d, 0, 12)
    corr = str(uuid.uuid4())
    msg = command("P3", 1, corr)
    asyncio.run(hub.handle(PREFIX + "ai/lozan/signal_command", json.dumps(msg).encode()))
    run(d, t, 10)
    signal = hub.state.signals["lozan"]
    assert signal["controller"]["phase_id"] == "P3" and signal["controller"]["mode"] == "remote"
    assert signal["controller"]["last_command"] == {
        "command_id": msg["payload"]["command_id"],
        "result": "applied",
    }
    assert d.link.sent[-1][1]["correlation_id"] == corr
    assert hub.state.rejected_count == 0


def test_state_is_sent_on_change_and_every_five_seconds():
    d = device()
    run(d, 0, 26)
    states = [m for topic, m in d.link.sent if topic == "control/lozan/state"]
    beats = [m for topic, m in d.link.sent if topic == "control/lozan/status"]
    assert 6 <= len(states) <= 9 and len(beats) == 3
    for m in states:
        parse(json.dumps(m), "controller_state")


@pytest.mark.parametrize("how", ["offline", "silent", "broker"])
def test_controller_goes_local_when_the_backend_is_gone(how):
    d = device()
    t = run(d, 0, 2)
    d.link.inbox.append((None, json.dumps(command("P1", 1)).encode()))
    t = run(d, t, 1)
    assert d.board.firmware.mode == "remote"
    if how == "offline":
        d.link.inbox.append(backend_status("offline"))
        run(d, t, 1, heartbeat=False)
    elif how == "broker":
        d.link.connected = False
        run(d, t, 1)
    else:
        run(d, t, 27, heartbeat=False)
    assert d.board.firmware.mode == "local_webster"


@pytest.mark.parametrize(
    ("fault", "event", "mode"),
    [("stuck", "interlock_triggered", "lockout"), ("hang", "watchdog_fallback", None)],
)
def test_faults_reach_the_backend_log(hub, fault, event, mode):
    d = device(hub, faults=[Fault.parse(f"{fault}:lozan@5")])
    run(d, 0, 70)
    assert event in [e["event_type"] for e in hub.logs.events]
    if mode:
        assert hub.state.signals["lozan"]["controller"]["mode"] == mode
    else:
        assert d.board.firmware.watchdog_ok  # recovered


def test_a_broken_message_does_not_stop_the_controller():
    d = device()
    d.link.inbox += [("control/lozan/signal_command", b"{"), ("backend/status", b"[]")]
    run(d, 0, 3)
    assert d.board.firmware.stage == "green"


# ---- V2I -----------------------------------------------------------------------------------
def feed(hub, messages):
    for m in messages:
        asyncio.run(hub.handle(PREFIX + "v2i/emergency/raw", json.dumps(m).encode()))


def test_a_whole_trip_is_verified(hub):
    t = Transponder("ambulance-sim-01", KEYS["ambulance-sim-01"], LIGHTS)
    feed(hub, [t.message(t.frame(p / 20)) for p in range(20)])
    assert hub.trips.is_active(t.request_id)
    feed(hub, [t.message(t.frame(1.0, cancel=True))])
    assert hub.state.rejected_count == 0 and not hub.trips.is_active(t.request_id)


def test_the_route_gets_shorter():
    t = Transponder("ambulance-sim-01", KEYS["ambulance-sim-01"], LIGHTS)
    routes = [json.loads(t.frame(p))["route_intersection_ids"] for p in (0, 0.1, 0.5, 1.0)]
    assert [len(r) for r in routes] == [6, 5, 3, 1]


@pytest.mark.parametrize("kind", ATTACKS)
def test_the_backend_rejects_every_attack(hub, kind):
    t = Transponder("ambulance-sim-01", KEYS["ambulance-sim-01"], LIGHTS)
    feed(hub, attack(kind, t, KEYS))
    assert hub.state.rejected_count == 1
    assert "V2I frame rejected" in str([e["message"] for e in hub.logs.events])
    assert not hub.trips.active  # no priority is left behind


# ---- settings --------------------------------------------------------------------------------
def test_environment_wins_over_the_env_file(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text("# X=1\nMQTT_HOST=file\nV2I_KEYS=a:00;b:11\n")
    monkeypatch.setenv("MQTT_HOST", "shell")
    monkeypatch.delenv("V2I_KEYS")
    env = environment(path)
    assert env["MQTT_HOST"] == "shell" and env["V2I_KEYS"] == "a:00;b:11" and "# X" not in env
