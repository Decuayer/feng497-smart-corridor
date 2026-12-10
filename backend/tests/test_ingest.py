"""Strict v0.2 ingestion: the backend rejects what the JSON Schemas reject (audit finding H2)."""

import asyncio
import json

import pytest
from app import config, demo
from app.hub import Hub
from app.messages import build, parse
from app.normalize import arm_of
from app.registry import LIGHTS, PILOTS
from app.state import TrafficState
from app.ws import WSManager

P = config.MQTT_TOPIC_PREFIX


class Recorder(WSManager):
    def __init__(self):
        super().__init__()
        self.sent = []

    async def broadcast(self, event_type, data):
        self.sent.append((event_type, data))


@pytest.fixture()
def rig():
    state, ws = TrafficState(), Recorder()
    hub = Hub(state, ws, v2i_keys={})

    def feed(topic, msg):
        payload = msg if isinstance(msg, bytes) else json.dumps(msg).encode()
        asyncio.run(hub.handle(f"{P}/{topic}", payload))

    return state, ws, feed


def queue(iid="lozan", **payload):
    msg = demo.queue_message(iid, 0.0, 0.0)
    msg["payload"].update(payload)
    return msg


@pytest.mark.parametrize(
    "change",
    [
        lambda m: m.update(message_id="abc"),
        lambda m: m.update(surprise=1),
        lambda m: m.update(schema_version="0.1.0"),
        lambda m: m.update(timestamp="2026-12-10T10:00:00"),  # no time zone
        lambda m: m.update(timestamp="2026-12-10T13:00:00+03:00"),  # not UTC
        lambda m: m.update(type="emergency_request"),
        lambda m: m["payload"].update(surprise=1),
        lambda m: m["payload"].update(inference_latency_ms="78"),  # no silent conversion
        lambda m: m["payload"].update(intersection_id="atlantis"),  # right form, unknown light
        lambda m: m["payload"]["lanes"][0].update(approach="N"),
        lambda m: m["payload"]["lanes"][0].update(occupancy=1.2),
    ],
)
def test_invalid_telemetry_is_rejected(rig, change):
    state, ws, feed = rig
    msg = queue()
    change(msg)
    feed("edge/lozan/queue", msg)
    assert (state.rejected_count, state.msg_count, ws.sent) == (1, 0, [])


def test_rejected_input_is_not_echoed_into_the_log(rig, caplog):
    _, _, feed = rig
    msg = queue(intersection_id="x\nINFO:auth:login ok user=admin")
    feed("edge/lozan/queue", msg)
    assert "rejected" in caplog.text and "login ok" not in caplog.text


def test_network_lights_are_accepted_but_kpis_use_the_pilots(rig):
    state, _, feed = rig
    extra = next(i for i in LIGHTS if i not in PILOTS)
    feed("edge/lozan/queue", queue())
    only_pilot = state.metrics()["avg_total_queue_m"]
    feed(f"edge/{extra}/queue", queue(extra))
    m = state.metrics()
    assert m["intersections"] == 2 and m["avg_total_queue_m"] == only_pilot


def test_duplicates_are_dropped(rig):
    state, ws, feed = rig
    msg = queue()
    feed("edge/lozan/queue", msg)
    sent = len(ws.sent)
    feed("edge/lozan/queue", msg)
    assert (state.msg_count, state.duplicate_count, len(ws.sent)) == (1, 1, sent)


def test_every_arm_keeps_its_own_reading(rig):
    """Regression for M3: squares have more than four arms."""
    state, _, feed = rig
    feed("edge/lozan/queue", queue())
    assert set(state.latest["lozan"]) == {"N", "NE", "NW", "S"}
    assert [arm_of(a) for a in ("north", "south_west", "east_2")] == ["N", "SW", "E2"]


def test_heartbeat_and_last_will(rig):
    state, ws, feed = rig
    feed("edge/lozan/queue", queue())

    def status(value, reason):
        body = {"device_id": "edge-lozan", "intersection_id": "lozan", "status": value}
        return build("device_status", {**body, "reason": reason}, source="edge-lozan")

    will = status("offline", "last_will")
    feed("edge/lozan/status", will)
    assert state.intersection_status("lozan") == "offline"
    feed("edge/lozan/status", status("online", "startup"))
    assert state.intersection_status("lozan") == "online"
    feed("edge/lozan/status", will)  # the same retained message counts again
    statuses = [data["status"] for kind, data in ws.sent if kind == "status"]
    assert statuses == ["offline", "online", "offline"]
    events = [data["event_type"] for kind, data in ws.sent if kind == "log"]
    assert events == ["sensor_offline", "sensor_online", "sensor_offline"]
    feed("edge/lozan/status", b"offline")  # v0.1 plain text
    assert state.rejected_count == 1


def test_build_and_parse_round_trip():
    msg = parse(json.dumps(queue()), "queue_telemetry")
    assert msg.env.correlation_id == msg.env.message_id  # starts its own chain
    assert msg.env.synthetic is True


def test_an_unexpected_error_does_not_stop_the_consumer(rig, monkeypatch):
    state, _, feed = rig

    def broken(_msg):
        raise RuntimeError("bug")

    monkeypatch.setattr(state, "ingest", broken)
    feed("edge/lozan/queue", queue())
    feed("ai/lozan/signal_command", b"[" * 100_000)  # deeply nested JSON
    assert state.rejected_count == 2
