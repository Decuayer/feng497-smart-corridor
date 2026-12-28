"""ai-bridge without SUMO and without a broker."""

import json
from types import SimpleNamespace

import pytest

from corridor_ai.bridge.actions import SimActions
from corridor_ai.bridge.commands import CommandStream
from corridor_ai.bridge.link import Client, LinkMonitor, MqttSettings, read_env_file
from corridor_ai.bridge.messages import (
    build,
    load_lights,
    log_event_payload,
    parse,
    request_to_v01,
)
from corridor_ai.bridge.runner import Bridge
from corridor_ai.bridge.world import Transponders
from corridor_ai.common.config import SignalLimits, load_experiment_config
from corridor_ai.common.log_events import build_log_event
from corridor_ai.common.registry import load_fixture
from corridor_ai.emergency.intake import parse_request
from corridor_ai.sim.phase_machine import PhaseMachine

LIMITS = SignalLimits()
RID = "0b7d3f52-1e44-4b8a-a1c9-5d2e7f9a1b30"


# ---- messages --------------------------------------------------------------------------------
def test_messages_are_validated_both_ways():
    body = {"device_id": "ai-bridge", "status": "online", "reason": "startup"}
    msg = build("device_status", body, sim_time_s=12)
    assert msg["timestamp"].endswith("Z") and not msg["timestamp"].startswith("2026-01-01")
    assert msg["sim_time_s"] == 12.0 and msg["synthetic"] is True
    assert parse(json.dumps(msg), "device_status") == msg
    with pytest.raises(ValueError):
        build("device_status", {**body, "status": "maybe"})
    with pytest.raises(ValueError):
        parse(json.dumps(msg), "signal_command")
    with pytest.raises(ValueError):
        parse("[]", "device_status")


def test_every_light_has_phases_and_lanes():
    lights = load_lights()
    assert len(lights) == 24 and sum(x.pilot for x in lights.values()) == 6
    assert all(x.phase_ids[0] == "P1" and x.lanes for x in lights.values())


def test_log_events_name_lights_by_registry_id():
    lights = load_lights()
    extra = next(x for x in lights.values() if not x.pilot)
    event = build_log_event(
        "ai", "info", "preemption_started", "x", 5.0, None, {"tls_id": extra.tls_id, "eta_s": 4.0}
    )
    body = log_event_payload(event, lights)
    assert body["intersection_id"] == extra.id and body["data"] == {"eta_s": 4.0}
    build("system_log_event", body)


def test_verified_request_is_accepted_by_the_preemption_manager():
    body = {
        "request_id": RID,
        "vehicle_id": "ambulance-sim-01",
        "vehicle_type": "ambulance",
        "request_type": "request",
        "priority": 1,
        "channel": "v2i_lora",
        "auth": {"verified": True, "method": "hmac_sha256", "verified_by": "backend"},
    }
    req, reason = parse_request(request_to_v01(build("emergency_request", body), "ev0"))
    assert reason is None and (req.request_id, req.sumo_vehicle_id) == (RID, "ev0")


# ---- commands --------------------------------------------------------------------------------
class OneLight:
    """Drives a real PhaseMachine for the light `cankaya` (three phases)."""

    def __init__(self, planned=None):
        self.light = next(x for x in load_lights().values() if x.id == "cankaya")
        self.tls = self.light.tls_id
        self.machine = PhaseMachine(self.tls, ["Grr", "rGr", "rrG"], LIMITS)
        self.sim = SimpleNamespace(
            machines={self.tls: self.machine}, cfg=SimpleNamespace(limits=LIMITS)
        )
        self.stream = CommandStream({self.tls: self.light}, [self.tls], 15_000)
        self.stream.planned = planned
        self.stream.restart(self.sim)
        self.t = 0

    def run(self, seconds, request=None, preempted=(), override=None):
        out = []
        for _ in range(seconds):
            self.machine.request(request)
            self.machine.next_state()
            self.t += 1
            held = {self.tls: preempted} if preempted else {}
            for body in self.stream.collect(self.sim, held, lambda _t: override):
                build("signal_command", body)
                out.append((self.t, body))
        return out


def test_first_command_is_the_first_change_then_the_green_is_extended():
    light = OneLight()
    assert light.run(12) == []
    ((t0, first),) = light.run(1, request=1)
    assert first["target_phase"] == {"phase_id": "P2", "green_duration_s": 10.0}
    kept = light.run(60)  # kept until the maximum green forces a change
    extensions = [b for _, b in kept if b["target_phase"]["phase_id"] == "P2"]
    assert len(extensions) >= 4
    sequence = [first["sequence"]] + [b["sequence"] for _, b in kept]
    assert sequence == list(range(1, len(sequence) + 1))


def test_extensions_never_exceed_the_maximum_green():
    light = OneLight()
    light.run(12)
    light.run(1, request=1)
    for _ in range(70):
        for _, body in light.run(1):
            if body["target_phase"]["phase_id"] == "P2":
                asked = light.machine.green_elapsed + body["target_phase"]["green_duration_s"]
                assert asked <= LIMITS.max_green_s


def test_a_planned_green_is_sent_once():
    light = OneLight(planned=lambda _tls, _phase: 26.0)
    light.run(12)
    ((_, first),) = light.run(1, request=1)
    assert first["target_phase"]["green_duration_s"] == 26.0
    assert light.run(4 + 25) == []


def test_preemption_is_announced_on_the_serving_green_only():
    light = OneLight()
    light.run(12)
    light.run(1, request=1)
    light.run(6)  # P2 is green
    override = ("emergency_preemption", "preemption", RID)
    assert light.run(1, preempted=(2,), override=override) == []  # will change to P3 anyway
    ((_, held),) = light.run(1, preempted=(1,), override=override)
    assert (held["mode"], held["issuer"]) == ("preemption", "emergency_preemption")
    assert held["emergency_request_id"] == RID


def test_new_session_after_a_link_loss():
    light = OneLight()
    light.run(12)
    old = light.run(1, request=1)[0][1]
    light.stream.restart(light.sim)
    assert light.run(10) == []  # silent until the next change
    new = light.run(10, request=2)[0][1]
    assert new["session_id"] != old["session_id"] and new["sequence"] == 1


# ---- emergency vehicles on demand --------------------------------------------------------------
class FakeSumo:
    """The few SUMO calls that emergency vehicles need."""

    def __init__(self):
        self.added, self.departed = [], []
        self.time_s = 10.0
        self.api = SimpleNamespace(
            vehicle=SimpleNamespace(
                add=lambda vid, route, **kw: self.added.append((vid, route, kw["typeID"])),
                getTypeID=lambda vid: next(t for v, _, t in self.added if v == vid),
                getIDList=lambda: self.departed,
                getPosition=lambda _v: (0, 0),
                getNextTLS=lambda _v: [],
                getSpeed=lambda _v: 10.0,
                getAngle=lambda _v: 0.0,
            ),
            simulation=SimpleNamespace(
                getDepartedIDList=lambda: self.departed, convertGeo=lambda *_: (27.14, 38.42)
            ),
        )


@pytest.fixture()
def demand_bridge():
    b = Bridge(load_fixture("osm_corridor_v1"), load_experiment_config(), "webster")
    b.sim, b._requests, b._own_events = FakeSumo(), set(), []
    b.submitted = []
    b.manager = SimpleNamespace(
        pending_messages={}, submit_message=lambda msg, _sim: b.submitted.append(msg)
    )
    b.transponders = Transponders({"ambulance-sim-01": bytes(32)}, b.lights)
    return b


def verified(kind, vehicle_type="ambulance"):
    body = {
        "request_id": RID,
        "vehicle_id": "ambulance-35-01",
        "vehicle_type": vehicle_type,
        "request_type": kind,
        "priority": 1,
        "channel": "v2i_lora",
        "auth": {"verified": True, "method": "hmac_sha256", "verified_by": "backend"},
    }
    return build("emergency_request", body, correlation_id=RID)


def test_outside_transponder_gets_one_vehicle_in_sumo(demand_bridge):
    b = demand_bridge
    for kind in ("request", "update", "update"):
        b.emergency(verified(kind, "fire_truck"))
    for name, kw in b._todo:
        SimActions(b.sim).apply(name, kw)  # what the next second does
    assert b.sim.added == [("demand1", "ev_konak_to_alsancak", "firebrigade")]
    assert [m["sim"]["sumo_vehicle_id"] for m in b.submitted] == ["demand1"]
    b.sim.departed = ["demand1"]
    assert b.transponders.collect(b.sim) == []  # no second transponder for the same vehicle
    b.manager.pending_messages["demand1"] = {}
    b.emergency(verified("cancel", "fire_truck"))
    assert b.submitted[-1]["request_type"] == "cancel" and not b.manager.pending_messages


def test_ambulance_on_demand_uses_a_simulated_transponder(demand_bridge):
    b = demand_bridge
    assert b.add_emergency() == "demand1"
    for name, kw in b._todo:
        SimActions(b.sim).apply(name, kw)
    b.sim.departed = ["demand1"]
    ((rid, frame),) = b.transponders.collect(b.sim)
    assert frame["key_id"] == "ambulance-sim-01"
    assert b.transponders.sumo_vehicle(rid) == "demand1"


# ---- link ------------------------------------------------------------------------------------
def test_link_needs_the_broker_and_a_fresh_backend_heartbeat():
    now = [0.0]
    m = LinkMonitor(clock=lambda: now[0])
    assert m.update(True) is None and not m.up  # no backend yet
    m.backend_status("online")
    assert m.update(True) is True
    now[0] = 1.0
    assert m.update(False) is None  # short interruption
    now[0] = 2.0
    assert m.update(True) is None and m.up
    m.backend_status("offline")  # last will of the backend
    assert m.update(True) is None
    now[0] = 4.5
    assert m.update(True) is False and not m.up
    m.backend_status("online")
    assert m.update(True) is True
    now[0] = 40.0  # silent backend
    m.update(True)
    now[0] = 43.0
    assert m.update(True) is False


def test_logs_wait_for_the_backend_but_commands_do_not():
    sent = []
    c = Client(MqttSettings(), "ai", "pw")
    c.client = SimpleNamespace(publish=lambda topic, *_a, **_k: sent.append(topic))
    c.send("logs/ai", {}, keep=True)  # broker away
    c.send("ai/lozan/signal_command", {})
    c.connected, c.hold = True, True  # broker back, backend still away
    c.send("logs/ai", {}, keep=True)
    c.tick()
    assert sent == []
    c.hold = False
    c.tick()
    assert sent == ["izmir/corridor/v1/logs/ai"] * 2


def test_env_file_values_may_contain_separators(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# comment=1\nV2I_KEYS=a:00;b:11\nEMPTY=\n\nURL=http://x/?a=b\n")
    assert read_env_file(path) == {"V2I_KEYS": "a:00;b:11", "EMPTY": "", "URL": "http://x/?a=b"}
