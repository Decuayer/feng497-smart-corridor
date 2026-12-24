"""One test per promise of the integrated system."""

import json
import time
import urllib.request
import uuid

import pytest
from conftest import API, DASHBOARD_URL, backend_ready, compose, wait_for
from testbench.contracts import build, parse, pilots
from testbench.fake_v2i import ATTACKS, Transponder, attack, read_keys
from websockets.sync.client import connect

PILOTS = set(pilots())


def decoded(link, type_):
    """(topic, message) of everything received so far; every message must be contract-valid."""
    return [(topic, parse(raw, type_)) for topic, raw in link.messages()]


def next_commands(controller):
    """Command ids a controller received, once the next regular command has arrived."""
    ids = []

    def received():
        ids.extend(m["payload"]["command_id"] for _, m in decoded(controller, "signal_command"))
        return ids

    return wait_for(received, 90, "a command for the controller")


def signal_command(yellow_s=3):
    body = {
        "command_id": str(uuid.uuid4()),
        "intersection_id": "cankaya",
        "session_id": str(uuid.uuid4()),
        "sequence": 1,
        "issuer": "webster",
        "mode": "adaptive",
        "target_phase": {"phase_id": "P1", "green_duration_s": 20},
        "transition": {"yellow_s": 3, "all_red_s": 1},
        "valid_for_ms": 5000,
    }
    msg = build("signal_command", body, "e2e-test")
    body["transition"]["yellow_s"] = yellow_s  # after the validation of our own message
    return msg


def test_dashboard_is_served():
    with urllib.request.urlopen(DASHBOARD_URL, timeout=10) as r:
        assert r.status == 200 and b"<html" in r.read()


def test_telemetry_reaches_the_websocket(api):
    ticket = api.post("/auth/ws-ticket")["ticket"]
    url = API.replace("http", "ws", 1) + f"/api/v1/ws?ticket={ticket}"
    seen = set()
    with connect(url) as ws:
        for _ in range(400):
            msg = json.loads(ws.recv(timeout=10))
            if msg["type"] == "telemetry":
                seen.add(msg["data"]["intersection_id"])
            if seen == PILOTS:
                break
    assert seen == PILOTS


def test_every_message_of_the_stack_is_accepted(api):
    before = api.get("/metrics")
    wait_for(
        lambda: api.get("/metrics")["messages_ingested"] > before["messages_ingested"] + 60,
        60,
        "60 more messages",
    )
    after = api.get("/metrics")
    assert after["messages_rejected"] == before["messages_rejected"] and after["online"] == 6


def test_controllers_follow_the_ai(api, mqtt):
    ai = mqtt("ai", "control/+/state")
    states = []

    def all_remote():
        states.extend(m["payload"] for _, m in decoded(ai, "controller_state"))
        done = {
            s["intersection_id"]
            for s in states
            if s["mode"] == "remote" and s.get("last_command", {}).get("result") == "applied"
        }
        return done == PILOTS

    wait_for(all_remote, 120, "an applied command on every controller")
    assert not any(s["interlock_tripped"] or not s["watchdog_ok"] for s in states)


def test_emergency_chain_keeps_one_correlation_id(api, mqtt):
    """signed frame -> verified request -> preemption -> forwarded command -> controller."""
    ai = mqtt("ai", "emergency/request", "control/+/state")
    compose("kill", "-s", "SIGUSR1", "ai-bridge")  # an extra ambulance
    requests, reported = set(), set()

    def chain():
        for topic, raw in ai.messages():
            if topic == "emergency/request":
                msg = parse(raw, "emergency_request")
                assert msg["payload"]["auth"]["verified"] is True
                assert msg["correlation_id"] == msg["payload"]["request_id"]
                requests.add(msg["correlation_id"])
            else:
                reported.add(parse(raw, "controller_state")["correlation_id"])
        return requests & reported

    trip = wait_for(chain, 180, "a controller state with the id of the trip").pop()
    events = {e["event_type"] for e in api.get(f"/logs?correlation_id={trip}&limit=1000")}
    assert {"emergency_request_received", "preemption_started", "signal_command_issued"} <= events
    commands = api.get(f"/commands?correlation_id={trip}")
    assert "preemption" in {c["mode"] for c in commands}
    assert "forwarded" in {c["decision"] for c in commands}


def test_unsafe_command_is_rejected_and_not_forwarded(api, mqtt):
    controller = mqtt("controller", "control/cankaya/signal_command")
    msg = signal_command(yellow_s=6)
    mqtt("ai").send("ai/cankaya/signal_command", msg)
    corr = msg["correlation_id"]
    rows = wait_for(lambda: api.get(f"/commands?correlation_id={corr}"), 10, "the rejection")
    assert rows[0]["decision"] == "rejected" and "yellow" in rows[0]["reason"]
    assert api.get(f"/logs?correlation_id={corr}")[0]["event_type"] == "signal_command_rejected"
    assert msg["payload"]["command_id"] not in next_commands(controller)


def test_the_ai_cannot_command_a_controller_directly(api, mqtt):
    """The broker drops the message: only the backend may write to control/..."""
    controller = mqtt("controller", "control/cankaya/signal_command")
    msg = signal_command()
    mqtt("ai").send("control/cankaya/signal_command", msg)
    assert msg["payload"]["command_id"] not in next_commands(controller)


@pytest.mark.parametrize("kind", ATTACKS)
def test_forged_emergency_requests_are_rejected(api, env, mqtt, kind):
    keys = read_keys(env["V2I_KEYS"])
    t = Transponder("firetruck-sim-01", keys["firetruck-sim-01"], pilots())
    before = api.get("/metrics")["messages_rejected"]
    radio, ai = mqtt("v2i"), mqtt("ai", "emergency/request")
    for msg in attack(kind, t, keys):
        radio.send("v2i/emergency/raw", msg)
    wait_for(lambda: api.get("/metrics")["messages_rejected"] > before, 10, "the rejection")
    ours: list[str] = []

    def arrived(count):  # the rejection counter can move before the good messages are delivered
        ours.extend(
            m["payload"]["request_type"]
            for _, m in decoded(ai, "emergency_request")
            if m["correlation_id"] == t.request_id
        )
        return len(ours) >= count

    expected = ["request", "cancel"] if kind == "replay" else []
    wait_for(lambda: arrived(len(expected)), 10, "the genuine messages")
    time.sleep(1)  # a forged message that got through would show up by now
    arrived(0)
    assert ours == expected


def test_briefing_is_grounded(api):
    briefing = wait_for(lambda: api.get("/briefings"), 180, "a briefing")[0]
    facts = {f["fact_id"] for f in briefing["facts"]}
    assert briefing["grounded"] is True and briefing["summary"]
    for a in briefing["alerts"]:
        assert a["fact_ids"] and set(a["fact_ids"]) <= facts


def test_outage_of_the_backend_means_local_control(api, mqtt):
    ai = mqtt("ai", "control/+/state")
    states = {}

    def modes(expected, some=False):
        for _, m in decoded(ai, "controller_state"):
            states[m["payload"]["intersection_id"]] = m["payload"]["mode"]
        match = [mode == expected for mode in states.values()]
        return len(states) == 6 and (any(match) if some else all(match))

    compose("stop", "backend")
    try:
        wait_for(lambda: modes("local_webster"), 40, "local control on every controller")
        time.sleep(5)  # the AI ignores interruptions of less than 2 s
    finally:
        compose("start", "backend")
    wait_for(backend_ready, 60, "the backend")
    wait_for(lambda: modes("remote", some=True), 120, "remote control again")
    found = wait_for(
        lambda: {e["event_type"] for e in api.get("/logs?component=ai&limit=1000")}
        >= {"link_lost", "fallback_webster_engaged", "link_restored"},
        30,
        "the log events of the outage",
    )
    assert found
