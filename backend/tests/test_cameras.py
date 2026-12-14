"""Live IZUM cameras: strict ingestion, bounds, health and observability only (ADR 0006)."""

import asyncio
import copy
import json
import os
import uuid
from pathlib import Path

# Must be set before the app is imported (as in test_api.py).
os.environ["MQTT_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "false"
os.environ["AUTH_ENABLED"] = "true"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["AUTH_USERS"] = "admin:adminpw:admin;op:oppw:operator"

import pytest
from app import auth, config, demo
from app.cameras import CameraStore
from app.hub import Hub
from app.main import app
from app.main import hub as app_hub
from app.messages import build, parse
from app.registry import CAMERAS
from app.state import TrafficState
from app.ws import WSManager
from fastapi.testclient import TestClient

P = config.MQTT_TOPIC_PREFIX
EXAMPLES = Path(__file__).resolve().parents[2] / "shared" / "contracts" / "schemas" / "v0.2"
OBS = json.loads((EXAMPLES / "examples" / "camera_observation.example.json").read_text("utf-8"))
HEALTH = json.loads((EXAMPLES / "examples" / "camera_health.example.json").read_text("utf-8"))
INVALID = sorted((EXAMPLES / "examples" / "invalid").glob("*.json"))
CAM = "tekel-meydani"
ATLANTIS = {**OBS["payload"]["intersection"], "id": "atlantis"}


class Recorder(WSManager):
    def __init__(self):
        super().__init__()
        self.sent = []

    async def broadcast(self, event_type, data):
        self.sent.append((event_type, json.loads(json.dumps(data))))

    def of(self, kind):
        return [d for k, d in self.sent if k == kind]


class Publisher:
    def __init__(self):
        self.topics = []

    async def publish(self, topic, msg, qos=1, retain=False):
        self.topics.append(topic)
        return True


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture()
def rig():
    clock, ws, pub = Clock(), Recorder(), Publisher()
    hub = Hub(TrafficState(), ws, pub, v2i_keys={}, cameras=CameraStore(clock))

    def feed(topic, msg):
        payload = msg if isinstance(msg, bytes) else json.dumps(msg).encode()
        asyncio.run(hub.handle(f"{P}/{topic}", payload))

    def tick(dt=1.0):
        clock.t += dt
        asyncio.run(hub.housekeeping())

    return hub, ws, pub, clock, feed, tick


def obs(camera_id=CAM, synthetic=False, **payload):
    """A fresh copy of the shared example (new message id)."""
    msg = copy.deepcopy(OBS)
    msg["message_id"] = msg["correlation_id"] = str(uuid.uuid4())
    msg["payload"].update(camera_id=camera_id, camera_ids=[camera_id], **payload)
    if synthetic:
        msg["synthetic"], msg["payload"]["source"] = True, "synthetic"
    return msg


def health(state, previous="ONLINE", camera_id=CAM):
    msg = copy.deepcopy(HEALTH)
    msg["message_id"] = msg["correlation_id"] = str(uuid.uuid4())
    msg["payload"].update(state=state, previous=previous, camera_id=camera_id)
    msg["payload"]["camera_ids"] = [camera_id]
    return msg


def topic(kind, camera_id=CAM):
    return f"edge/cameras/{camera_id}/{kind}"


def logs(ws):
    return [d for d in ws.of("log") if d["event_type"].startswith("sensor_")]


# ---- parsing and rejection ----------------------------------------------------------------
def test_examples_are_accepted_and_keep_null(rig):
    hub, ws, _, _, feed, _ = rig
    feed(topic("observation"), obs())
    feed(topic("health"), health("ONLINE", "STARTING"))
    assert hub.cameras.metrics()["messages_rejected"] == hub.state.rejected_count == 0
    view = hub.cameras.detail(CAM).model_dump(mode="json")
    counts = view["observation"]["counts_by_class"]
    assert counts["ambulance"] is None and counts["fire_truck"] is None and counts["bus"] == 0
    assert view["provenance"] == {
        "source": "live_izum",
        "synthetic": False,
        "label": "LIVE · IZUM camera",
    }
    assert [x["lane_map_id"] for x in view["observation"]["lanes"]] == [
        "north_east_2_1",
        "north_east_2_2",
        "north_east_1",
    ]
    assert len(view["detections"]) == 3


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.stem)
def test_invalid_examples_are_rejected_and_counted(rig, path):
    hub, ws, _, _, feed, _ = rig
    msg = json.loads(path.read_text("utf-8"))
    kind = "observation" if msg["type"] == "camera_observation" else "health"
    feed(topic(kind), msg)
    assert hub.cameras.rejected["invalid"] == 1 and hub.state.rejected_count == 0
    assert ws.sent == [] and hub.cameras.cams == {}


@pytest.mark.parametrize(
    "where, msg, reason",
    [
        (topic("observation", "other-camera"), obs(), "topic_mismatch"),
        (topic("health", "other-camera"), health("OFFLINE"), "topic_mismatch"),
        (topic("observation", "Bad_Id"), obs(), "bad_topic"),
        (topic("observation", "x" * 65), obs(), "bad_topic"),
        (topic("observation"), {**obs(), "synthetic": True}, "provenance_mismatch"),
        (topic("observation"), obs(synthetic=True) | {"synthetic": False}, "provenance_mismatch"),
        (topic("observation"), b"{not json", "invalid"),
        (topic("observation"), health("OFFLINE"), "invalid"),  # wrong type for the topic
        (topic("observation"), obs(intersection=ATLANTIS), "invalid"),  # right form, no light
    ],
)
def test_bad_camera_messages_are_counted_by_reason_and_dropped(rig, where, msg, reason):
    hub, ws, _, _, feed, _ = rig
    feed(where, msg)
    assert hub.cameras.rejected == {reason: 1} and hub.state.rejected_count == 0
    assert ws.sent == [] and hub.cameras.cams == {}


def test_rejected_input_is_not_echoed_into_the_log(rig, caplog):
    _, _, _, _, feed, _ = rig
    feed(topic("observation"), obs(camera_id="x\nINFO:auth:login ok user=admin"))
    assert "rejected" in caplog.text and "login ok" not in caplog.text


def test_duplicates_are_dropped(rig):
    hub, ws, _, clock, feed, _ = rig
    msg = obs()
    feed(topic("observation"), msg)
    clock.t += 5
    feed(topic("observation"), msg)
    assert hub.cameras.duplicates == 1 and len(ws.of("camera")) == 1
    assert len(hub.cameras.history(CAM, "1", 100)) == 1


# ---- dispatch: camera and intersection topics never shadow each other ----------------------
def test_camera_topics_and_intersection_topics_do_not_shadow_each_other(rig):
    hub, ws, _, _, feed, _ = rig
    # edge/{iid}/... with iid "cameras" is an unknown light, not a camera.
    feed("edge/cameras/queue", demo.queue_message("lozan", 0.0, 0.0))
    status = {"device_id": "edge-x", "intersection_id": "cameras", "status": "online"}
    feed("edge/cameras/status", build("device_status", status, source="edge-x"))
    assert hub.state.rejected_count == 2 and hub.cameras.received == 0
    assert "cameras" not in hub.state.latest and hub.state.devices == {}
    # A camera may be called like a topic word: it is still a camera.
    for cid in ("queue", "status"):
        feed(topic("observation", cid), obs(camera_id=cid))
    assert {"queue", "status"} <= set(hub.cameras.cams) and hub.state.rejected_count == 2
    feed(topic("observation", "BAD"), obs())  # a camera reject is not an intersection reject
    assert hub.state.rejected_count == 2 and hub.cameras.rejected["bad_topic"] == 1
    # Intersection telemetry still goes to the intersection state, not to the cameras.
    feed("edge/lozan/queue", demo.queue_message("lozan", 0.0, 0.0))
    assert "lozan" in hub.state.latest and "lozan" not in hub.cameras.cams
    assert hub.cameras.received == 3


# ---- bounds ----------------------------------------------------------------------------------
def test_unknown_cameras_beyond_the_cap_are_rejected(rig, monkeypatch):
    hub, _, _, _, feed, _ = rig
    monkeypatch.setattr(config, "CAMERA_MAX_TRACKED", 3)
    for i in range(5):
        feed(topic("observation", f"cam-{i}"), obs(camera_id=f"cam-{i}", intersection=None))
    assert sorted(hub.cameras.cams) == ["cam-0", "cam-1", "cam-2"]
    assert hub.cameras.rejected["over_cap"] == 2
    feed(topic("observation"), obs())  # registered cameras are always tracked
    assert CAM in hub.cameras.cams and hub.cameras.rejected["over_cap"] == 2


def test_history_is_a_1hz_ring_buffer(rig, monkeypatch):
    hub, _, _, clock, feed, _ = rig
    monkeypatch.setattr(config, "CAMERA_HISTORY_LEN", 5)
    clock.t = 2_000_000.0
    for i in range(20):  # 2 Hz for 10 s
        lanes = copy.deepcopy(OBS["payload"]["lanes"])
        lanes[0]["count"] = i
        feed(topic("observation"), obs(lanes=lanes))
        clock.t += 0.5
    rows = hub.cameras.history(CAM, "north_east_2_1", 1000)
    # One sample per second, the last observation of each second, at most 5.
    assert [r.count for r in rows] == [11, 13, 15, 17, 19]
    assert hub.cameras.history(CAM, "1", 2) == rows[-2:]
    assert hub.cameras.history(CAM, "no_such_lane", 10) is None
    assert hub.cameras.history(CAM, "9", 10) is None


def test_only_the_latest_detections_are_kept(rig):
    hub, _, _, clock, feed, _ = rig
    feed(topic("observation"), obs())
    clock.t += 1
    one = [{"cls": "bus", "conf": 0.5, "xyxy": [1.0, 2.0, 3.0, 4.0]}]
    feed(topic("observation"), obs(detections=one))
    assert hub.cameras.detail(CAM).model_dump(mode="json")["detections"] == one


def test_websocket_events_are_rate_limited_and_coalesced(rig):
    hub, ws, _, clock, feed, tick = rig
    clock.t = 3_000_000.0
    sent_at = []
    for second in range(5):
        for i in range(10):  # 10 Hz input
            lanes = copy.deepcopy(OBS["payload"]["lanes"])
            lanes[2]["stopped"] = second * 10 + i
            before = len(ws.of("camera"))
            feed(topic("observation"), obs(lanes=lanes))
            sent_at += [clock.t] * (len(ws.of("camera")) - before)
            clock.t += 0.1
        before = len(ws.of("camera"))
        asyncio.run(hub.housekeeping())
        sent_at += [clock.t] * (len(ws.of("camera")) - before)
    # Never more than CAMERA_WS_MAX_HZ (1) events in any one-second window ...
    gaps = [b - a for a, b in zip(sent_at, sent_at[1:], strict=False)]
    assert all(gap >= 1 / config.CAMERA_WS_MAX_HZ - 1e-9 for gap in gaps)
    assert 4 <= len(sent_at) <= 6
    # ... and the held-back data is not lost: the last event has the latest values.
    tick(1.0)
    last = ws.of("camera")[-1]["observation"]["lanes"][2]
    assert last["stopped"] == 49
    assert all("detections" not in d for d in ws.of("camera"))


def test_store_refuses_settings_without_bounds(monkeypatch):
    monkeypatch.setattr(config, "CAMERA_WS_MAX_HZ", 0)
    with pytest.raises(ValueError):
        CameraStore()


# ---- stale and health ----------------------------------------------------------------------
def test_stale_is_detected_by_housekeeping_with_one_log_event(rig):
    hub, ws, _, clock, feed, tick = rig
    for _ in range(30):  # normal operation: no log event per observation
        feed(topic("observation"), obs())
        tick(0.5)
    assert logs(ws) == [] and hub.cameras.summary(CAM).state == "ONLINE"
    tick(config.CAMERA_STALE_AFTER_S - 0.5)  # exactly at the limit: not yet stale
    assert hub.cameras.summary(CAM).stale is False
    tick(1.0)  # within CAMERA_STALE_AFTER_S + 1 s
    s = hub.cameras.summary(CAM)
    assert s.stale is True and s.state == "STALE" and s.reported_state == "ONLINE"
    for _ in range(5):
        tick()
    off = logs(ws)
    assert [e["event_type"] for e in off] == ["sensor_offline"]
    assert off[0]["severity"] == "warning" and "intersection_id" not in off[0]
    assert off[0]["data"]["detector_id"] == f"izum-camera:{CAM}"
    assert [h["state"] for h in ws.of("camera_health")] == ["ONLINE", "STALE"]
    feed(topic("observation"), obs())
    tick()
    events = logs(ws)
    assert [e["event_type"] for e in events] == ["sensor_offline", "sensor_online"]
    assert events[0]["correlation_id"] == events[1]["correlation_id"]  # one outage
    assert hub.cameras.metrics()["online"] == 1


def test_health_transitions_are_deduplicated(rig):
    hub, ws, _, _, feed, tick = rig
    feed(topic("observation"), obs())
    for state, previous in [
        ("DEGRADED", "ONLINE"),  # still up: no log event
        ("BACKOFF", "DEGRADED"),  # down
        ("BACKOFF", "DEGRADED"),  # retained again after a reconnect
        ("OFFLINE", "BACKOFF"),  # still down
        ("ONLINE", "OFFLINE"),  # up
    ]:
        feed(topic("health"), health(state, previous))
    tick()
    assert [e["event_type"] for e in logs(ws)] == ["sensor_offline", "sensor_online"]
    assert [h["state"] for h in ws.of("camera_health")] == [
        "ONLINE",
        "DEGRADED",
        "BACKOFF",
        "OFFLINE",
        "ONLINE",
    ]


def test_a_retained_health_before_the_first_observation_is_not_an_outage(rig):
    hub, ws, _, _, feed, tick = rig
    feed(topic("health"), health("ONLINE", "STARTING"))
    tick(0.5)
    feed(topic("observation"), obs())
    tick()
    assert logs(ws) == []
    s = hub.cameras.summary(CAM)
    assert s.state == "ONLINE" and not s.stale


def test_camera_rejects_never_move_the_intersection_metrics(rig, monkeypatch):
    """Rule 2: camera counters live under /metrics.cameras only."""
    hub, _, _, _, feed, _ = rig
    feed("edge/lozan/queue", demo.queue_message("lozan", 0.0, 0.0))
    before = {k: v for k, v in hub.state.metrics().items() if k != "uptime_s"}
    prom = {k: v for k, v in hub.state.prometheus(0).items() if "uptime" not in k}
    feed(topic("observation", "other-camera"), obs())  # topic_mismatch
    feed(topic("observation"), b"{not json")  # invalid
    feed(topic("health"), {**health("OFFLINE"), "synthetic": True})  # provenance_mismatch

    def boom(*_):
        raise RuntimeError("store bug")

    monkeypatch.setattr(hub.cameras, "observe", boom)
    feed(topic("observation"), obs())  # unexpected error
    assert {k: v for k, v in hub.state.metrics().items() if k != "uptime_s"} == before
    assert {k: v for k, v in hub.state.prometheus(0).items() if "uptime" not in k} == prom
    assert hub.cameras.metrics()["rejected_by_reason"] == {
        "bad_topic": 0,
        "invalid": 1,
        "topic_mismatch": 1,
        "provenance_mismatch": 1,
        "over_cap": 0,
        "error": 1,
    }
    camera_prom = hub.cameras.prometheus()
    assert camera_prom["camera_messages_rejected_total"] == ("counter", 4)
    assert camera_prom["camera_messages_rejected_error_total"] == ("counter", 1)


# ---- rule 1: observability only ------------------------------------------------------------
def _control_state(hub):
    s = hub.state
    return copy.deepcopy(
        {
            "latest": dict(s.latest),
            "history": {k: list(v) for k, v in s.history.items()},
            "last_seen": s.last_seen,
            "offline": s.offline,
            "emergencies": s.emergencies,
            "signals": s.signals,
            "devices": s.devices,
            "links": s.links,
            "counters": (s.msg_count, s.rejected_count, s.duplicate_count, len(s._seen)),
            "metrics": {k: v for k, v in s.metrics().items() if k != "uptime_s"},
            "trips": vars(hub.trips),
            "gateway": {k: v for k, v in vars(hub.gateway).items() if k != "trips"},
            "commands": list(hub.logs.commands),
        }
    )


def test_camera_data_never_changes_control_state(rig):
    """A camera observation changes no intersection, signal, emergency or KPI state, and
    nothing goes to control/..., ai/... or edge/{id}/queue."""
    hub, ws, pub, _, feed, tick = rig
    feed("edge/lozan/queue", demo.queue_message("lozan", 0.0, 0.0))  # some state to keep
    feed("edge/alsancak_station/queue", demo.queue_message("alsancak_station", 0.0, 0.0))
    before, sent_before = _control_state(hub), len(ws.sent)
    for i in range(100):
        feed(topic("observation"), obs(synthetic=i % 2 == 0))
        if i % 25 == 0:
            feed(topic("health"), health("OFFLINE"))
            feed(topic("health"), health("ONLINE", "OFFLINE"))
        tick(0.3)
    tick(config.CAMERA_STALE_AFTER_S + 1)  # stale -> log event
    assert _control_state(hub) == before
    assert set(pub.topics) == {"logs/backend"}  # only the log events of the transitions
    kinds = {k for k, _ in ws.sent[sent_before:]}
    assert kinds <= {"camera", "camera_health", "log"}
    assert logs(ws)  # the transitions were logged, without an intersection
    assert all("intersection_id" not in e for e in logs(ws))


# ---- demo mode -------------------------------------------------------------------------------
def test_demo_cameras_are_synthetic_and_valid(rig):
    hub, ws, _, _, feed, _ = rig
    cam = CAMERAS[CAM]
    msg = demo.camera_message(cam, 12.0)
    parsed = parse(json.dumps(msg), "camera_observation")
    assert parsed.env.synthetic is True and parsed.body.source == "synthetic"
    assert parsed.body.counts_by_class.ambulance is None
    assert [lane.id for lane in parsed.body.lanes] == [x["lane_id"] for x in cam["lanes"]]
    feed(topic("health"), demo.camera_health_message(cam, "ONLINE", "STARTING"))
    feed(topic("observation"), msg)
    assert hub.cameras.rejected == {} and hub.state.rejected_count == 0
    assert hub.cameras.summary(CAM).provenance.label == "SYNTHETIC"


def test_demo_cameras_go_stale_then_offline_and_recover(rig):
    """The demo shows every camera state: ONLINE, STALE (silent), OFFLINE, ONLINE again."""
    hub, ws, _, clock, feed, tick = rig
    assert [demo.camera_demo_phase(t) for t in (0, 239, 240, 269, 270, 299, 300)] == [
        "online", "online", "stall", "stall", "offline", "offline", "online",
    ]  # fmt: skip

    async def afeed(topic_, msg):
        await hub.handle(f"{P}/{topic_}", json.dumps(msg).encode())

    states, before = [], "online"
    for t in range(0, 320):
        asyncio.run(demo._demo_cameras(afeed, float(t), before))
        before = demo.camera_demo_phase(t)
        tick(1.0)
        states.append(hub.cameras.summary(CAM).state)
    assert states[:239] == ["ONLINE"] * 239
    assert "STALE" in states[240:270] and states[269] == "STALE"
    assert set(states[270:300]) == {"OFFLINE"} and states[305] == "ONLINE"
    assert hub.cameras.rejected == {}
    assert [e["event_type"] for e in logs(ws)] == ["sensor_offline", "sensor_online"]


def test_demo_camera_outages_can_be_switched_off(rig, monkeypatch):
    """DEMO_CAMERA_OUTAGES=false: the demo camera stays ONLINE (presentations)."""
    hub, ws, _, _, _, tick = rig
    monkeypatch.setattr(demo.config, "DEMO_CAMERA_OUTAGES", False)
    assert {demo.camera_demo_phase(t) for t in range(0, 600, 5)} == {"online"}
    assert demo.camera_demo_phase(250, outages=True) == "stall"

    async def afeed(topic_, msg):
        await hub.handle(f"{P}/{topic_}", json.dumps(msg).encode())

    states, before = set(), "online"
    for t in range(0, 320):
        asyncio.run(demo._demo_cameras(afeed, float(t), before))
        before = demo.camera_demo_phase(t)
        tick(1.0)
        states.add(hub.cameras.summary(CAM).state)
    assert states == {"ONLINE"} and logs(ws) == []


# ---- REST and WebSocket ----------------------------------------------------------------------
@pytest.fixture()
def client():
    auth.reset_rate_limits()
    with TestClient(app) as c:
        yield c


def _login(c):
    r = c.post("/auth/login", json={"username": "op", "password": "oppw"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _feed_app(c, where, msg):
    c.portal.call(app_hub.handle, f"{P}/{where}", json.dumps(msg).encode())


def test_camera_endpoints_need_a_login(client):
    for path in ("/cameras", f"/cameras/{CAM}", f"/cameras/{CAM}/history?lane=1"):
        assert client.get(path).status_code == 401
        assert client.get(f"/api/v1{path}").status_code == 401


def test_camera_endpoints(client):
    h = _login(client)
    listed = client.get("/api/v1/cameras", headers=h).json()
    assert CAM in [c["camera_id"] for c in listed]  # registered, listed before any data
    _feed_app(client, topic("observation"), obs())
    listed = client.get("/api/v1/cameras", headers=h).json()
    cam = next(c for c in listed if c["camera_id"] == CAM)
    assert cam["intersection"]["id"] == "alsancak_station" and cam["queue_is_estimate"]
    assert "detections" not in cam
    assert cam["observation"]["counts_by_class"]["ambulance"] is None  # null, not 0, not absent
    detail = client.get(f"/api/v1/cameras/{CAM}", headers=h).json()
    assert detail["observation"]["counts_by_class"]["fire_truck"] is None
    assert len(detail["detections"]) == 3
    hist = client.get(f"/api/v1/cameras/{CAM}/history?lane=north_east_1", headers=h).json()
    assert hist and set(hist[0]) == {"ts", "count", "stopped", "queue_m"}
    assert client.get(f"/api/v1/cameras/{CAM}/history?lane=3", headers=h).json() == hist
    assert client.get("/api/v1/cameras/nope", headers=h).status_code == 404
    assert client.get("/api/v1/cameras/nope/history?lane=1", headers=h).status_code == 404
    assert client.get(f"/api/v1/cameras/{CAM}/history?lane=x9", headers=h).status_code == 404
    for bad in ("", "?lane=1&limit=0", "?lane=1&limit=1001"):
        assert client.get(f"/api/v1/cameras/{CAM}/history{bad}", headers=h).status_code == 422
    text = json.dumps([listed, detail]).lower()
    assert "http" not in text and "url" not in text  # numbers and boxes only
    m = client.get("/api/v1/metrics", headers=h).json()
    assert m["cameras"]["messages_received"] >= 1 and "online" in m  # intersection keys stay
    prom = client.get("/prometheus").text
    assert "corridor_camera_messages_received_total" in prom
    assert "corridor_camera_messages_rejected_over_cap_total 0" in prom


def test_camera_endpoints_are_documented(client):
    paths = client.get("/openapi.json").json()["paths"]
    for path in ("/api/v1/cameras", "/api/v1/cameras/{camera_id}"):
        schema = json.dumps(paths[path]["get"]["responses"]["200"])
        assert "Camera" in schema


def test_websocket_snapshot_and_camera_events(client):
    h = _login(client)
    ticket = client.post("/api/v1/auth/ws-ticket", headers=h).json()["ticket"]
    with client.websocket_connect(f"/api/v1/ws?ticket={ticket}") as ws:
        snap = ws.receive_json()
        assert snap["type"] == "snapshot" and CAM in [
            c["camera_id"] for c in snap["data"]["cameras"]
        ]
        client.portal.call(asyncio.sleep, 1.01)  # past the rate limit of earlier tests
        _feed_app(client, topic("observation"), obs())
        while (msg := ws.receive_json())["type"] != "camera":
            pass
        data = msg["data"]
        assert data["camera_id"] == CAM and "detections" not in data
        assert data["observation"]["counts_by_class"]["ambulance"] is None
        assert data["provenance"]["label"] == "LIVE · IZUM camera"


# ---- bench simulator -------------------------------------------------------------------------
def _fake_camera():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "simulator" / "fake_camera.py"
    spec = importlib.util.spec_from_file_location("fake_camera", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fake_camera_messages_are_valid_and_synthetic(rig):
    fake = _fake_camera()
    hub, _, _, _, feed, _ = rig
    cam = fake.CAMERAS[CAM]
    for t in (0.0, 30.0, 50.0, 80.0):  # red, red, green, green
        msg = fake.observation(cam, t)
        assert parse(json.dumps(msg), "camera_observation").body.source == "synthetic"
        assert msg["synthetic"] is True
        assert msg["payload"]["counts_by_class"]["fire_truck"] is None
        feed(topic("observation"), msg)
    feed(topic("health"), fake.health(cam, "OFFLINE", "ONLINE", "simulated_outage"))
    assert hub.cameras.rejected == {} and hub.state.rejected_count == 0

    def queue(t):
        return sum(x["queue_m"] for x in fake.observation(cam, t)["payload"]["lanes"])

    queues = [queue(40.0), queue(85.0)]
    assert queues[0] > queues[1]  # long queue at the end of red, discharged late in green


def test_fake_camera_outage_schedule():
    fake = _fake_camera()
    down = [t for t in range(240) if fake.in_outage(t, 120, 15)]
    assert down == [*range(105, 120), *range(225, 240)]
    assert not any(fake.in_outage(t, 0, 15) for t in range(240))
