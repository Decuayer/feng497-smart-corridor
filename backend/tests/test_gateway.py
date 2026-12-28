"""Command gateway, V2I verification and logs: what may reach the AI and the controllers."""

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from app import config
from app.hub import Hub
from app.messages import build, parse
from app.registry import LIGHTS
from app.state import TrafficState
from app.v2i import parse_keys, sign
from app.ws import WSManager

P = config.MQTT_TOPIC_PREFIX
KEY = bytes(range(32))
VEHICLE = "ambulance-01"


class Recorder(WSManager):
    def __init__(self):
        super().__init__()
        self.sent = []

    async def broadcast(self, event_type, data):
        self.sent.append((event_type, data))


class Broker:
    def __init__(self):
        self.out, self.up = [], True

    async def publish(self, topic, msg, qos=1, retain=False):
        if self.up:
            self.out.append((topic, msg, retain))
        return self.up

    def on(self, topic):
        return [m for t, m, _ in self.out if t == topic]


class Rig:
    def __init__(self):
        self.broker = Broker()
        self.hub = Hub(TrafficState(), Recorder(), self.broker, {VEHICLE: KEY, "other": bytes(32)})
        self.session = str(uuid.uuid4())
        self.seq = 0

    def feed(self, topic, msg):
        payload = msg if isinstance(msg, bytes) else json.dumps(msg).encode()
        asyncio.run(self.hub.handle(f"{P}/{topic}", payload))

    def command(self, iid="lozan", phase="P1", green=20.0, t=0.0, env=None, **over):
        """Send one command and return the gateway's decision."""
        self.seq += 1
        body = {
            "command_id": str(uuid.uuid4()),
            "intersection_id": iid,
            "session_id": self.session,
            "sequence": self.seq,
            "issuer": "marl_ppo",
            "mode": "adaptive",
            "target_phase": {"phase_id": phase, "green_duration_s": green},
            "transition": {"yellow_s": 3, "all_red_s": 1},
            "valid_for_ms": 5000,
            **over,
        }
        corr = over.get("emergency_request_id")
        msg = build("signal_command", body, source="ai", correlation_id=corr, sim_time_s=t)
        self.feed(f"ai/{iid}/signal_command", {**msg, **(env or {})})
        return self.hub.logs.commands[-1]

    def raw(self, key=KEY, key_id=VEHICLE, **over):
        frame = {
            "request_id": self.trip,
            "vehicle_id": VEHICLE,
            "vehicle_type": "ambulance",
            "request_type": "request",
            "issued_at": datetime.now(timezone.utc).isoformat(),
            "counter": 1,
            "route_intersection_ids": ["montro", "lozan"],
            **over,
        }
        return {**sign(frame, key), "key_id": key_id, "channel": "simulation"}

    trip = "0b7d3f52-1e44-4b8a-a1c9-5d2e7f9a1b30"

    def v2i(self, body=None, **over):
        """Send a raw frame; True if the backend issued a verified request for it."""
        before = len(self.broker.on("emergency/request"))
        self.feed("v2i/emergency/raw", build("v2i_emergency_raw", body or self.raw(**over)))
        return len(self.broker.on("emergency/request")) > before

    def events(self, event_type):
        return [e for e in self.hub.logs.events if e["event_type"] == event_type]

    @property
    def forwarded(self):
        return [t for t, _, _ in self.broker.out if t.startswith("control/")]


@pytest.fixture()
def rig():
    return Rig()


# ---- gateway -------------------------------------------------------------------------------
def test_valid_command_is_forwarded_with_its_correlation_id(rig):
    row = rig.command()
    assert row["decision"] == "forwarded"
    (msg,) = rig.broker.on("control/lozan/signal_command")
    assert msg["correlation_id"] == row["correlation_id"] and msg["source"] == "backend"
    assert parse(json.dumps(msg), "signal_command").body.target_phase.phase_id == "P1"
    assert not any(retain for _, _, retain in rig.broker.out)  # commands are never retained


@pytest.mark.parametrize(
    "field, over",
    [
        ("green_duration_s", {"green": 9.9}),
        ("green_duration_s", {"green": 60.1}),
        ("yellow_s", {"transition": {"yellow_s": 6, "all_red_s": 1}}),
        ("all_red_s", {"transition": {"yellow_s": 3, "all_red_s": 0}}),
        ("all_red_s", {"transition": {"yellow_s": 3}}),
        ("atlantis", {"iid": "atlantis"}),
    ],
)
def test_unsafe_or_malformed_commands_are_rejected(rig, field, over):
    row = rig.command(**over)
    assert field in row["reason"] and ";" not in row["reason"]  # rejected for this alone
    assert (row["decision"], row["rule"]) == ("rejected", "schema")
    assert row["correlation_id"]  # the chain stays traceable
    assert rig.events("signal_command_rejected") and not rig.forwarded


def test_unknown_phase_is_rejected(rig):
    assert rig.command(phase="P9")["rule"] == "phase_plan"
    assert not rig.forwarded


def test_old_command_is_rejected(rig):
    old = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat()
    assert rig.command(env={"timestamp": old})["rule"] == "freshness"


def test_minimum_green_before_a_change(rig):
    rig.command(phase="P1", t=100)  # green from 104
    assert rig.command(phase="P2", t=113)["rule"] == "min_green"
    assert rig.command(phase="P2", t=114)["decision"] == "forwarded"


def test_maximum_green_over_extensions(rig):
    rig.command(phase="P1", green=40, t=0)  # green from 4
    assert rig.command(phase="P1", green=30, t=34)["decision"] == "forwarded"  # 30 + 30
    assert rig.command(phase="P1", green=30, t=35)["rule"] == "max_green"


def test_real_time_clock_is_used_without_sim_time(rig):
    rig.command(phase="P1", t=None)
    assert rig.command(phase="P2", t=None)["rule"] == "min_green"
    assert rig.command(phase="P2", t=500)["rule"] == "session"  # no switching of clocks


def test_replayed_and_out_of_order_commands(rig):
    rig.command(t=0)
    rig.seq -= 1
    assert rig.command(t=1)["rule"] == "sequence"
    old, rig.session, rig.seq = rig.session, str(uuid.uuid4()), 0
    assert rig.command(t=0)["decision"] == "forwarded"
    rig.session, rig.seq = old, 99
    assert rig.command(t=50)["rule"] == "session"


def test_a_rejected_command_changes_nothing(rig):
    rig.command(phase="P1", t=0)
    rig.command(phase="P2", t=5)  # too early
    assert rig.command(phase="P1", green=10, t=6)["decision"] == "forwarded"


def test_sim_only_lights_are_shown_but_not_commanded(rig):
    light = next(i for i, x in LIGHTS.items() if x["actuation"] == "sim_only")
    assert rig.command(iid=light)["decision"] == "sim_only"
    assert rig.hub.state.signals[light]["requested_phase"] == "P1" and not rig.forwarded


def test_command_without_broker_is_reported(rig):
    rig.broker.up = False
    assert rig.command()["decision"] == "not_delivered"


# ---- emergencies ---------------------------------------------------------------------------
def preempt(rig, mode="preemption", t=0.0, rid=Rig.trip):
    return rig.command(issuer="emergency_preemption", mode=mode, t=t, emergency_request_id=rid)


def test_preemption_needs_a_verified_request(rig):
    assert preempt(rig)["rule"] == "emergency"
    assert rig.v2i()
    row = preempt(rig, t=1.0)
    assert (row["decision"], row["correlation_id"]) == ("forwarded", rig.trip)
    (request,) = rig.broker.on("emergency/request")
    assert request["correlation_id"] == rig.trip and request["payload"]["auth"]["verified"] is True


def test_after_the_trip_only_recovery_is_allowed(rig):
    rig.v2i()
    preempt(rig)
    assert rig.v2i(request_type="cancel", counter=2)
    assert not rig.hub.state.emergencies
    assert preempt(rig, t=20)["rule"] == "emergency"
    assert preempt(rig, mode="recovery", t=20)["decision"] == "forwarded"


def test_replayed_frame_is_rejected(rig):
    body = rig.raw()
    assert rig.v2i(body)
    assert not rig.v2i(body)


@pytest.mark.parametrize(
    "over",
    [
        {"key": bytes(32)},  # signed with another key
        {"key_id": "unknown"},
        {"key": bytes(32), "key_id": "other"},  # a valid key, but of another vehicle
        {"issued_at": "2026-01-01T00:00:00+00:00"},
        {"request_type": "cancel"},  # no active trip
        {"route_intersection_ids": ["atlantis"]},
        {"surprise": 1},
    ],
)
def test_untrusted_frames_are_rejected(rig, over):
    assert not rig.v2i(**over)
    assert not rig.hub.state.emergencies and rig.hub.state.rejected_count == 1
    assert "rejected" in rig.hub.logs.events[-1]["message"]


def test_update_restores_a_trip_after_a_restart(rig):
    assert rig.v2i(request_type="update", counter=7)
    assert preempt(rig)["decision"] == "forwarded"
    assert len(rig.events("emergency_request_received")) == 1


def test_changed_frame_is_rejected(rig):
    body = rig.raw()
    body["frame"] = rig.raw(priority=1, counter=2)["frame"]
    assert not rig.v2i(body)


def test_silent_vehicle_is_released(rig, monkeypatch):
    rig.v2i()
    asyncio.run(rig.hub.housekeeping())
    assert rig.hub.state.emergencies
    monkeypatch.setattr(config, "EMERGENCY_TIMEOUT_S", -1)
    asyncio.run(rig.hub.housekeeping())
    assert not rig.hub.state.emergencies
    assert rig.broker.on("emergency/request")[-1]["payload"]["request_type"] == "cancel"


def test_key_configuration():
    assert parse_keys("") == {}
    assert parse_keys(f"a:{'0' * 64}; b:{'1' * 64}").keys() == {"a", "b"}
    for bad in ("a:1234", "a", f":{'0' * 64}", f"a:{'z' * 64}"):
        with pytest.raises(ValueError):
            parse_keys(bad)


# ---- controllers and logs --------------------------------------------------------------------
def controller_state(mode="remote", **over):
    body = {"intersection_id": "lozan", "mode": mode, "stage": "green", "phase_id": "P1", **over}
    return build("controller_state", body, source="controller-lozan")


def test_controller_state_and_its_events(rig):
    rig.feed("control/lozan/state", controller_state())
    for _ in range(2):  # reported twice, logged once
        rig.feed("control/lozan/state", controller_state("lockout", interlock_tripped=True))
    rig.feed("control/lozan/state", controller_state("local_webster"))
    assert len(rig.events("interlock_triggered")) == 1
    fallback = rig.events("fallback_webster_engaged")
    assert len(fallback) == 1 and fallback[0]["severity"] == "warning"
    assert rig.hub.state.signals["lozan"]["controller"]["mode"] == "local_webster"


def test_the_local_plan_before_the_first_command_is_no_warning(rig):
    rig.feed("control/lozan/state", controller_state("local_webster"))
    assert [e["severity"] for e in rig.events("fallback_webster_engaged")] == ["info"]
    rig.feed("control/lozan/state", controller_state("remote"))
    rig.feed("control/lozan/state", controller_state("local_webster"))
    assert [e["severity"] for e in rig.events("fallback_webster_engaged")].count("warning") == 1


def test_log_events_are_stored_and_filtered(rig):
    def event(component, text):
        body = {"component": component, "severity": "info", "event_type": "other", "message": text}
        return build("system_log_event", body, source=component)

    rig.feed("logs/ai", event("ai", "one"))
    rig.feed("logs/ai", event("edge", "pretends to be the AI topic"))
    rig.feed("logs/edge", event("edge", "two"))
    rows = rig.hub.logs.query(rig.hub.logs.events, 10)
    assert [r["message"] for r in rows] == ["two", "one"]
    assert len(rig.hub.logs.query(rig.hub.logs.events, 10, component="ai")) == 1
    assert len(rig.hub.logs.query(rig.hub.logs.events, 1)) == 1


def test_an_outage_has_one_correlation_id(rig):
    def status(value):
        body = {"device_id": "cam-1", "intersection_id": "lozan", "status": value}
        rig.feed("edge/lozan/status", build("device_status", {**body, "reason": "heartbeat"}))

    for value in ("online", "offline", "offline", "online", "online", "offline"):
        status(value)
    events = [(e["event_type"], e["correlation_id"]) for e in rig.hub.logs.events]
    assert [e for e, _ in events] == ["sensor_offline", "sensor_online", "sensor_offline"]
    assert events[0][1] == events[1][1] != events[2][1]


def test_briefing_is_stored_and_must_be_grounded(rig):
    example = Path(__file__).parents[2] / "shared/contracts/schemas/v0.2/examples"
    msg = json.loads((example / "operator_briefing.example.json").read_text(encoding="utf-8"))
    rig.feed("ai/briefing", msg)
    rig.feed("ai/briefing", msg)  # retained: delivered again after a reconnect
    assert [b["provider"] for b in rig.hub.logs.briefings] == ["template"]
    msg["message_id"] = str(uuid.uuid4())
    msg["payload"]["grounded"] = False
    rig.feed("ai/briefing", msg)
    assert len(rig.hub.logs.briefings) == 1 and rig.hub.state.rejected_count == 1
