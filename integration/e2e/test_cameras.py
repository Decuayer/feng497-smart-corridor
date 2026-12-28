"""Live camera path, end to end: fake IZUM camera -> broker -> backend -> REST and WebSocket.

The stack's `fake-camera` service (profiles demo and bench) publishes SYNTHETIC or RECORDED
observations for tekel-meydani. It is observability only: stopping it must not move any light,
signal or emergency state, and its outage is one sensor_offline log event without an
intersection_id.
"""

import json
import time
from datetime import datetime

from conftest import API, compose, wait_for
from websockets.sync.client import connect

CAM = "tekel-meydani"
DETECTOR = f"izum-camera:{CAM}"
LIGHT = "alsancak_station"  # the light the camera looks at


def _camera(api):
    return api.get(f"/cameras/{CAM}")


def _online(api):
    cam = _camera(api)
    return cam if cam["state"] == "ONLINE" and not cam["stale"] else None


def _ts(event):
    return datetime.fromisoformat(event["ts"].replace("Z", "+00:00")).timestamp()


def _camera_events(api, since):
    """This camera's up/down log events. The fake camera simulates the whole registry fleet,
    so stopping it takes every camera down at once: the backend then logs one aggregated event
    per direction (ADR 0007, CAMERA_LOG_AGGREGATE). Such an event counts for this camera when
    it lists it, with the camera's own outage id as correlation id."""
    events = []
    for kind in ("sensor_offline", "sensor_online"):
        events += api.get(f"/logs?event_type={kind}&component=backend&limit=1000")
    mine = []
    for e in events:
        data = e.get("data") or {}
        if data.get("detector_id") == DETECTOR:
            mine.append(e)
        elif data.get("aggregated") and CAM in data.get("camera_ids", []):
            mine.append({**e, "correlation_id": data["outages"][CAM]})
    return sorted((e for e in mine if _ts(e) >= since), key=_ts)


def _intersection_state(api):
    """What the camera must never change."""
    views = api.get("/intersections")
    return {
        "intersections": sorted(v["intersection_id"] for v in views),
        "online": sorted(v["intersection_id"] for v in views if v["status"] == "online"),
        "signals": sorted(s["intersection_id"] for s in api.get("/signals")),
        "rejected": api.get("/metrics")["messages_rejected"],
    }


def test_camera_observations_reach_rest_and_the_websocket(api):
    cam = wait_for(lambda: _online(api), 30, f"{CAM} ONLINE over REST")
    # `make demo` replays a recording, the plain stack is synthetic; neither may ever say LIVE
    assert cam["provenance"] in (
        {"source": "synthetic", "synthetic": True, "label": "SYNTHETIC"},
        {"source": "recorded_izum", "synthetic": False, "label": "RECORDED · IZUM camera"},
    )
    assert cam["intersection"]["id"] == LIGHT and cam["registered"]
    obs = cam["observation"]
    assert obs["lanes"] and obs["counts_by_class"]["ambulance"] is None  # null, never 0
    first = obs["ts"]
    wait_for(lambda: _camera(api)["observation"]["ts"] != first, 10, "a newer observation")
    detail = _camera(api)
    for box in detail["detections"]:  # numbers and box coordinates only
        assert set(box) <= {"cls", "conf", "xyxy"} and len(box["xyxy"]) == 4
    assert "http" not in json.dumps(detail).lower()  # no stream URL anywhere

    ticket = api.post("/auth/ws-ticket")["ticket"]
    url = API.replace("http", "ws", 1) + f"/api/v1/ws?ticket={ticket}"
    events, deadline = [], time.monotonic() + 30
    with connect(url) as ws:
        snapshot = json.loads(ws.recv(timeout=10))
        assert snapshot["type"] == "snapshot"
        assert CAM in {c["camera_id"] for c in snapshot["data"]["cameras"]}
        while time.monotonic() < deadline and len(events) < 3:
            msg = json.loads(ws.recv(timeout=10))
            if msg["type"] == "camera" and msg["data"]["camera_id"] == CAM:
                events.append((time.monotonic(), msg["data"]))
    assert len(events) == 3, "no `camera` events within 30 s"
    assert all("detections" not in d for _, d in events)  # boxes: REST only
    gaps = [b[0] - a[0] for a, b in zip(events, events[1:], strict=False)]
    assert min(gaps) > 0.5  # coalesced to at most one event per second (CAMERA_WS_MAX_HZ=1)


def test_camera_outage_is_logged_once_and_isolated(api):
    """Stop the fake camera: OFFLINE and STALE, one sensor_offline, nothing else moves."""
    wait_for(lambda: (s := _intersection_state(api))["online"] == s["intersections"],
             60, "every intersection online")  # fmt: skip
    before = _intersection_state(api)
    light_before = api.get(f"/intersections/{LIGHT}")
    # The fake camera has its own 15 s outage every 120 s: start right after an ONLINE reading, but
    # not before the end of that outage is logged (next 1-s tick); it is not part of this test.
    wait_for(lambda: _online(api), 60, f"{CAM} ONLINE before the outage")
    time.sleep(2.5)
    since = time.time() - 1

    compose("stop", "fake-camera")  # SIGTERM: a clean OFFLINE health message, then silence
    try:
        down = wait_for(
            lambda: (c := _camera(api))["state"] in ("OFFLINE", "STALE") and c, 20, "camera down"
        )
        assert down["reported_state"] == "OFFLINE"
        wait_for(lambda: _camera(api)["stale"], 20, "camera stale (no observation)")
        offline = wait_for(lambda: _camera_events(api, since), 10, "the sensor_offline event")
        time.sleep(3)  # a duplicate would show up by now
        events = _camera_events(api, since)
        assert [e["event_type"] for e in events] == ["sensor_offline"], events
        assert events[0].get("intersection_id") is None  # no light loses data
        assert offline[0]["correlation_id"]

        # Isolation: the camera outage moves no intersection, signal or emergency state.
        # A light joins the list at its first phase change, so the list may grow, but never shrink.
        after = _intersection_state(api)
        assert set(before.pop("signals")) <= set(after.pop("signals"))
        assert after == before
        light = api.get(f"/intersections/{LIGHT}")
        assert light["status"] == "online" and light_before["status"] == "online"
        assert not [e for e in api.get("/emergencies") if CAM in json.dumps(e)]
        assert not api.get(f"/commands?correlation_id={events[0]['correlation_id']}")
    finally:
        compose("start", "fake-camera")

    wait_for(lambda: _online(api), 30, f"{CAM} ONLINE again")
    back = wait_for(lambda: len(_camera_events(api, since)) >= 2 and _camera_events(api, since),
                    20, "the sensor_online event")  # fmt: skip
    assert [e["event_type"] for e in back] == ["sensor_offline", "sensor_online"]
    assert back[0]["correlation_id"] == back[1]["correlation_id"]  # one id per outage
    assert api.get("/metrics")["messages_rejected"] == before["rejected"]
