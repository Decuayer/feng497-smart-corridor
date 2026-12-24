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


def test_a_recording_is_labelled_with_its_own_time_and_never_live(rig):
    hub, _, _, _, feed, _ = rig
    msg = obs()
    msg["payload"].update(source="recorded_izum", recorded_at="2026-12-18T09:03:20Z")
    feed(topic("observation"), msg)
    view = hub.cameras.detail(CAM).model_dump(mode="json")
    assert view["provenance"] == {
        "source": "recorded_izum",
        "synthetic": False,
        "label": "RECORDED · IZUM camera",
    }
    assert view["observation"]["recorded_at"].startswith("2026-12-18T09:03:20")


@pytest.mark.parametrize(
    "change",
    [{"source": "recorded_izum"}, {"source": "live_izum", "recorded_at": "2026-12-18T09:03:20Z"}],
)
def test_a_recording_without_its_time_or_a_live_picture_with_one_is_rejected(rig, change):
    hub, _, _, _, feed, _ = rig
    msg = obs()
    msg["payload"].update(change)
    feed(topic("observation"), msg)
    assert hub.cameras.metrics()["messages_rejected"] == 1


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
        "north_east_1",
        "north_east_2",
        "north_east_2_1",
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
    rows = hub.cameras.history(CAM, "north_east_1", 1000)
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
    # The stream camera goes stale on its own; the whole demo fleet goes offline and comes back
    # at once: one aggregated log event per direction, not one per camera.
    events = logs(ws)
    own = [e["event_type"] for e in events if e["data"].get("camera_id") == CAM]
    many = [e for e in events if e["data"].get("aggregated")]
    assert own == ["sensor_offline"]
    assert [e["event_type"] for e in many] == ["sensor_offline", "sensor_online"]
    assert CAM not in many[0]["data"]["camera_ids"] and CAM in many[1]["data"]["camera_ids"]
    assert len(events) == 3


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
    hist = client.get(f"/api/v1/cameras/{CAM}/history?lane=north_east_2_1", headers=h).json()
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


# ---- camera fleet (docs/decisions/0007-camera-fleet.md) -----------------------------------
FLEET = sorted(CAMERAS)  # every registered camera: 60+ since the fleet
OFFLINE = {i for i, c in CAMERAS.items()
           if (c.get("review") or {}).get("verdict") == "offline_at_source"}  # fmt: skip
ANIMATED = [i for i in FLEET if i not in OFFLINE]  # no made-up numbers for the others


def test_a_camera_that_is_offline_at_the_source_says_so_and_gets_no_demo_data():
    assert OFFLINE and not OFFLINE & {c["camera_id"] for c in demo.demo_fleet(0)}
    view = CameraStore().summary(sorted(OFFLINE)[0])
    assert view.review.verdict == "offline_at_source" and view.observation is None


def snap(camera_id, interval=300.0, synthetic=True):
    """A snapshot-camera observation without lanes (whole-picture counts)."""
    msg = obs(camera_id, synthetic=synthetic, lanes=[], stopped=None)
    msg["payload"]["intersection"] = None
    msg["payload"]["sampling"] = {"mode": "snapshot", "expected_interval_s": interval}
    return msg


def test_the_registry_holds_the_fleet():
    assert len(FLEET) >= 60
    modes = {c["sampling"]["mode"] for c in CAMERAS.values()}
    assert modes == {"stream", "snapshot"} and CAMERAS[CAM]["sampling"]["mode"] == "stream"


def test_snapshot_cameras_go_stale_after_k_times_their_interval(rig):
    hub, ws, _, clock, feed, tick = rig
    other = next(c for c in FLEET if c != CAM)
    feed(topic("observation", other), snap(other, interval=120))
    tick(config.CAMERA_STALE_AFTER_S + 5)  # a stream camera would be stale by now
    s = hub.cameras.summary(other)
    assert s.state == "ONLINE" and not s.stale and s.stale_after_s == 2.5 * 120
    assert s.sampling.mode == "snapshot" and s.observation.stopped is None  # null, never 0
    tick(2.5 * 120 - config.CAMERA_STALE_AFTER_S - 5 + 1)
    assert hub.cameras.summary(other).state == "STALE"
    # Before its first message a registered camera takes its interval from the registry.
    reg = CAMERAS[FLEET[-1]]["sampling"]["expected_interval_s"]
    assert hub.cameras.stale_after(FLEET[-1]) == max(config.CAMERA_STALE_AFTER_S, 2.5 * reg)


def test_null_stopped_and_queue_reach_the_views(rig):
    hub, _, _, _, feed, tick = rig
    lanes = copy.deepcopy(OBS["payload"]["lanes"])
    for lane in lanes:
        lane["stopped"] = lane["queue_m"] = None
    feed(topic("observation"), obs(lanes=lanes, stopped=None))
    tick()
    view = hub.cameras.summary(CAM).observation
    assert [lane.stopped for lane in view.lanes] == [None] * len(lanes)
    assert [lane.queue_m for lane in view.lanes] == [None] * len(lanes)
    history = hub.cameras.history(CAM, "1", 10)
    assert history[-1].stopped is None and history[-1].queue_m is None


def test_sixty_five_cameras_do_not_flood_clients_and_aggregate_their_logs(rig):
    hub, ws, _, clock, feed, tick = rig
    clock.t = 5_000_000.0
    assert len(FLEET) >= 60
    per_camera: dict[str, list[float]] = {}

    def record(start):
        for kind, data in ws.sent[start:]:
            items = (
                data["cameras"] if kind == "camera_batch" else [data] if kind == "camera" else []
            )
            for item in items:
                per_camera.setdefault(item["camera_id"], []).append(clock.t)

    for _ in range(4):  # 4 s of every camera at 5 Hz
        for _ in range(5):
            start = len(ws.sent)
            for cid in FLEET:
                feed(topic("observation", cid), snap(cid, interval=60))
            record(start)
            clock.t += 0.2
        start = len(ws.sent)
        asyncio.run(hub.housekeeping())
        record(start)
    assert set(per_camera) == set(FLEET)
    for times in per_camera.values():  # at most one camera event per camera and second
        assert all(b - a >= 1 - 1e-9 for a, b in zip(times, times[1:], strict=False))
    ticks = [k for k, _ in ws.sent if k == "camera_batch"]
    assert len(ticks) <= 4  # at most one batch per tick
    assert logs(ws) == []  # first sighting of healthy cameras is not an event
    tick(2.5 * 60 + 1)  # the whole fleet goes stale in one tick
    down = logs(ws)
    assert (
        len(down) == 1 and down[0]["data"]["aggregated"] and down[0]["data"]["count"] == len(FLEET)
    )
    assert down[0]["event_type"] == "sensor_offline" and "intersection_id" not in down[0]
    batch = [d for k, d in ws.sent if k == "camera_batch"][-1]
    assert len(batch["health"]) == len(FLEET) and all(
        h["state"] == "STALE" for h in batch["health"]
    )
    assert hub.cameras.metrics()["tracked"] == len(FLEET)


def test_a_few_transitions_stay_single_log_events(rig, monkeypatch):
    hub, ws, _, _, feed, tick = rig
    monkeypatch.setattr(config, "CAMERA_LOG_AGGREGATE", 5)
    for cid in FLEET[:4]:
        feed(topic("observation", cid), snap(cid, interval=4))
    tick(11)
    assert [e["data"].get("camera_id") for e in logs(ws)] == FLEET[:4]


@pytest.mark.parametrize("cameras", [1, 10])
def test_back_online_and_down_again_within_a_second_is_logged_in_that_order(rig, cameras):
    hub, ws, _, _, feed, tick = rig
    fleet = FLEET[:cameras]

    def all_report(state, previous):
        for cid in fleet:
            feed(topic("health", cid), health(state, previous, camera_id=cid))

    for cid in fleet:
        feed(topic("observation", cid), snap(cid, interval=60))
    all_report("OFFLINE", "ONLINE")
    tick()
    all_report("ONLINE", "OFFLINE")
    for cid in fleet:
        feed(topic("observation", cid), snap(cid, interval=60))
    all_report("OFFLINE", "ONLINE")  # before the next tick
    tick()
    down, up, again = logs(ws)  # one entry per direction, single or aggregated
    assert [e["event_type"] for e in (down, up, again)] == [
        "sensor_offline", "sensor_online", "sensor_offline"]  # fmt: skip
    # the last word of the log is what is true now
    assert hub.cameras.detail(fleet[0]).state == "OFFLINE"


def test_fleet_data_never_changes_control_state(rig):
    """Rule 1 with 60+ cameras, live and synthetic, mapped and unmapped."""
    hub, ws, pub, _, feed, tick = rig
    feed("edge/lozan/queue", demo.queue_message("lozan", 0.0, 0.0))
    before, sent_before = _control_state(hub), len(ws.sent)
    for i in range(3):
        for n, cid in enumerate(FLEET):
            feed(topic("observation", cid), snap(cid, interval=60, synthetic=n % 2 == 0))
            if i == 1 and n % 3 == 0:
                feed(topic("health", cid), health("OFFLINE", camera_id=cid))
        tick(1)
    tick(200)
    assert _control_state(hub) == before
    assert set(pub.topics) == {"logs/backend"}
    assert {k for k, _ in ws.sent[sent_before:]} <= {
        "camera",
        "camera_health",
        "camera_batch",
        "log",
    }
    assert all("intersection_id" not in e for e in logs(ws))


def test_unregistered_cameras_beyond_the_raised_cap_are_rejected(rig, monkeypatch):
    hub, _, _, _, feed, _ = rig
    assert config.CAMERA_MAX_TRACKED >= 150
    monkeypatch.setattr(config, "CAMERA_MAX_TRACKED", len(FLEET) + 2)
    for cid in FLEET:
        feed(topic("observation", cid), snap(cid))
    for i in range(4):
        feed(topic("observation", f"test-cam-{i}"), snap(f"test-cam-{i}"))
    assert hub.cameras.metrics()["tracked"] == len(FLEET) + 2
    assert hub.cameras.rejected["over_cap"] == 2


def test_camera_list_filters(client):
    h = _login(client)
    every = client.get("/api/v1/cameras", headers=h).json()
    assert len(every) >= 60
    snaps = client.get("/api/v1/cameras?mode=snapshot", headers=h).json()
    streams = client.get("/api/v1/cameras?mode=stream", headers=h).json()
    assert len(snaps) + len(streams) == len(every) and CAM in [c["camera_id"] for c in streams]
    mapped = client.get("/api/v1/cameras?mapped=true", headers=h).json()
    unmapped = client.get("/api/v1/cameras?mapped=false", headers=h).json()
    assert len(mapped) + len(unmapped) == len(every)
    assert all(c["intersection"] for c in mapped) and not any(c["intersection"] for c in unmapped)
    at = client.get("/api/v1/cameras?intersection=alsancak_station", headers=h).json()
    assert CAM in [c["camera_id"] for c in at]
    roi = client.get("/api/v1/cameras?has_roi=true", headers=h).json()
    with_roi = {cid for cid, c in CAMERAS.items() if c.get("roi")}
    assert CAM in with_roi and {c["camera_id"] for c in roi} == with_roi
    unknown = client.get("/api/v1/cameras?state=UNKNOWN,stale", headers=h).json()
    assert all(c["state"] in (None, "STALE") for c in unknown)
    assert client.get("/api/v1/cameras?state=BROKEN", headers=h).status_code == 422
    assert client.get("/api/v1/cameras?mode=video", headers=h).status_code == 422
    assert client.get("/api/v1/cameras?intersection=X", headers=h).status_code == 422
    first = every[0]
    assert {"sampling", "priority_tier", "has_roi", "stale_after_s"} <= set(first)


def test_demo_fleet_is_synthetic_spread_and_partly_silent(rig, monkeypatch):
    hub, ws, _, _, _, tick = rig
    fleet = demo.demo_fleet()
    assert len(fleet) == len(ANIMATED) and fleet[0]["priority_tier"] == 1
    assert len(demo.demo_fleet(5)) == 5
    silent = [c for c in fleet if demo.demo_silent(c)]
    assert 0 < len(silent) < len(fleet) / 4 and all(demo.demo_mode(c) == "snapshot" for c in silent)
    snap_cam = next(c for c in fleet if demo.demo_mode(c) == "snapshot" and not demo.demo_silent(c))
    due = [s for s in range(60) if demo.demo_due(snap_cam, s, every=30)]
    assert len(due) == 2 and due[1] - due[0] == 30
    msg = demo.camera_message(snap_cam, 10.0)
    body = parse(json.dumps(msg), "camera_observation").body
    assert body.sampling.mode == "snapshot" and body.lanes == [] and msg["synthetic"] is True


def test_fake_camera_fleet_mode():
    fake = _fake_camera()
    ids = fake.fleet(0)
    assert len(ids) == len(ANIMATED) and fake.CAMERAS[ids[0]]["priority_tier"] == 1
    other = next(c for c in ids if fake.mode_of(fake.CAMERAS[c]) == "snapshot")
    sampling = fake.sampling_of(fake.CAMERAS[other], 2.0, 20.0)
    msg = fake.observation(fake.CAMERAS[other], 5.0, sampling)
    body = parse(json.dumps(msg), "camera_observation").body
    assert body.sampling.expected_interval_s == 20.0 and body.lanes == []
    assert sum(fake.due(other, s, 20.0) for s in range(100)) == 5


# ---- flow counts (tracking cameras) ----------------------------------------------------------
def _flow(start, window=300, inbound=31):
    f = copy.deepcopy(OBS["payload"]["flow"])
    f.update(window_s=window, bin_start=start)
    f["lanes"][0]["inbound"] = inbound
    return f


def test_flow_bins_are_kept_per_window_and_a_resent_bin_replaces(rig):
    hub, _, _, _, feed, _ = rig
    feed(topic("observation"), obs(flow=_flow("2026-12-12T12:25:00Z")))
    feed(topic("observation"), obs(flow=_flow("2026-12-12T12:30:00Z", inbound=5)))
    feed(topic("observation"), obs(flow=_flow("2026-12-12T12:30:00Z", inbound=6)))  # re-sent
    feed(topic("observation"), obs(flow=_flow("2026-12-12T12:34:00Z", window=60)))
    plain = obs()
    del plain["payload"]["flow"]
    before = hub.cameras.received
    feed(topic("observation"), plain)  # observations without a bin keep the bins
    assert hub.cameras.received == before + 1 and not hub.cameras.rejected
    five = hub.cameras.flows(CAM, 300, 100)
    assert [f.lanes[0].inbound for f in five] == [31, 6]
    assert len(hub.cameras.flows(CAM, 60, 100)) == 1
    s = hub.cameras.summary(CAM)
    assert s.flow.last_5min.lanes[0].inbound == 6 and s.flow.last_1min.window_s == 60


def test_cameras_without_tracking_have_no_flow(rig):
    hub, _, _, _, feed, _ = rig
    msg = obs()
    del msg["payload"]["flow"]
    feed(topic("observation"), msg)
    assert hub.cameras.summary(CAM).flow is None
    assert hub.cameras.flows(CAM, 300, 10) == []


def test_flow_endpoint(client):
    h = _login(client)
    _feed_app(client, topic("observation"), obs(flow=_flow("2026-12-12T13:00:00Z")))
    rows = client.get(f"/api/v1/cameras/{CAM}/flows", headers=h).json()
    assert rows[-1]["bin_start"].startswith("2026-12-12T13:00") and rows[-1]["lanes"]
    assert client.get(f"/api/v1/cameras/{CAM}/flows?window_s=120", headers=h).status_code == 422
    assert client.get("/api/v1/cameras/nope/flows", headers=h).status_code == 404
    assert client.get(f"/cameras/{CAM}/flows").status_code == 401


# ---- emergency vehicles seen by a camera: observability only (ADR 0006, ADR 0008) ----------
def _seen(ws):
    return [e for e in ws.of("log") if (e.get("data") or {}).get("kind")
            == "camera_emergency_vehicle_seen"]  # fmt: skip


def test_an_ambulance_seen_is_a_log_event_and_never_a_preemption(rig):
    hub, ws, pub, clock, feed, tick = rig
    counts = copy.deepcopy(OBS["payload"]["counts_by_class"])
    feed("edge/lozan/queue", demo.queue_message("lozan", 0.0, 0.0))
    before = _control_state(hub)
    for _ in range(5):  # one event per class and camera within the cool-down
        feed(topic("observation"), obs(counts_by_class=counts | {"ambulance": 1}))
        tick(1.0)
    events = _seen(ws)
    assert len(events) == 1 and events[0]["severity"] == "info"
    assert events[0]["data"]["class"] == "ambulance" and "no preemption" in events[0]["message"]
    assert _control_state(hub) == before  # no emergency, no trip, no command
    assert set(pub.topics) == {"logs/backend"}  # nothing to control/... or ai/...
    clock.t += config.CAMERA_EV_SIGHTING_COOLDOWN_S
    feed(topic("observation"), obs(counts_by_class=counts | {"ambulance": 2}))
    assert len(_seen(ws)) == 2


def test_unknown_or_zero_emergency_counts_say_nothing(rig):
    _, ws, _, _, feed, tick = rig
    counts = copy.deepcopy(OBS["payload"]["counts_by_class"])
    feed(topic("observation"), obs(counts_by_class=counts | {"ambulance": None}))
    feed(topic("observation"), obs(counts_by_class=counts | {"ambulance": 0, "fire_truck": 0}))
    tick(1.0)
    assert _seen(ws) == []


def test_replayed_recording_follows_the_contract_and_starts_again(rig):
    hub, _, _, _, feed, _ = rig
    fake = _fake_camera()
    cam = dict(fake.CAMERAS["tekel-meydani"])
    lane = cam["lanes"][0]["lane_id"]
    cam["recording"] = {
        "session": "s",
        "start": "2026-12-18T09:00:49Z",
        "seconds": [[0, {"car": 3}, {lane: [2, 1]}], [2, {"car": 5}, {lane: [4, 4]}]],
    }
    seen = []
    for t in (0.0, 1.0, 2.5, 3.0):  # second 1 has no picture; 3 is the start again
        msg = fake.recorded_observation(cam, t)
        assert msg["synthetic"] is False and "flow" not in msg["payload"]
        feed(topic("observation"), msg)
        view = hub.cameras.detail("tekel-meydani").model_dump(mode="json")
        seen.append(
            (view["observation"]["lanes"][0]["stopped"], view["observation"]["recorded_at"][17:19])
        )
    assert seen == [(1, "49"), (1, "50"), (4, "51"), (1, "49")]
    assert hub.cameras.metrics()["messages_rejected"] == 0


def test_several_recordings_from_one_folder(tmp_path):
    for name in ("a", "b"):
        (tmp_path / f"{name}.replay.json").write_text(json.dumps({"camera_id": name}))
    fake = _fake_camera()
    found = fake.load_recordings(f"{tmp_path}/a.replay.json,b.replay.json")
    assert [r["camera_id"] for r in found] == ["a", "b"]
    assert fake.load_recordings("") == []
