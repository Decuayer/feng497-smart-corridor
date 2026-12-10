import asyncio
import itertools
import json
import os
from datetime import datetime, timezone

# Must be set before the app is imported.
os.environ["MQTT_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "false"
os.environ["AUTH_ENABLED"] = "true"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["AUTH_USERS"] = "admin:adminpw:admin;op:oppw:operator"

import jwt
import pytest
from app import auth, config
from app.main import app, hub, state
from app.messages import build
from app.models import Link
from app.v2i import sign
from fastapi.testclient import TestClient
from routing import bpr
from starlette.websockets import WebSocketDisconnect


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    auth.reset_rate_limits()
    yield
    auth.reset_rate_limits()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def login(c, user="op", pw="oppw"):
    r = c.post("/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---- BPR (unchanged) ---------------------------------------------------------------
def test_bpr_free_flow_and_congestion():
    link = Link(id="x", t0_s=100, capacity_vph=1000, volume_vph=0)
    assert bpr.link_time(link) == pytest.approx(100)
    link.volume_vph = 1000  # v/c = 1 -> 1.15 * t0
    assert bpr.link_time(link) == pytest.approx(115)


def test_assignment_spreads_load():
    main = [Link(id="m", t0_s=240, capacity_vph=1800, volume_vph=0)]
    alt = [Link(id="a", t0_s=300, capacity_vph=1800, volume_vph=0)]
    split = bpr.incremental_assignment({"main": main, "alt": alt}, 6000, 60)
    assert split["alt"] > 0 and split["main"] > split["alt"]
    assert sum(split.values()) == pytest.approx(6000, abs=1)


# ---- ingestion (unchanged logic, now read through an authenticated client) --------------
QUEUE_TOPIC = f"{config.MQTT_TOPIC_PREFIX}/edge/lozan/queue"
EMERGENCY_TOPIC = f"{config.MQTT_TOPIC_PREFIX}/v2i/emergency/raw"


MONTRO_TOPIC = f"{config.MQTT_TOPIC_PREFIX}/edge/montro/queue"


def message(type_, body, **env):
    return json.dumps({**build(type_, body, source="test-client"), **env}).encode()


def good_payload(env=None, **over):
    p = {
        "intersection_id": "lozan",
        "inference_latency_ms": 78,
        "lanes": [
            {
                "lane_id": "north_1",
                "approach": "north",
                "queue_vehicles": 7,
                "queue_length_m": 42.5,
                "occupancy": 0.61,
                "counts": {"car": 6, "bus": 1, "ambulance": 1},
            },
            {
                "lane_id": "north_2",
                "approach": "north",
                "queue_vehicles": 3,
                "queue_length_m": 20.0,
                "occupancy": 0.41,
                "counts": {"car": 3},
            },
        ],
    }
    p.update(over)
    return message("queue_telemetry", p, **(env or {}))


VEHICLE, KEY = "sim-ambulance-01", bytes(range(32))
_counter = itertools.count()


def emergency_payload(**over):
    frame = {
        "request_id": "0b7d3f52-1e44-4b8a-a1c9-5d2e7f9a1b30",
        "vehicle_id": VEHICLE,
        "vehicle_type": "ambulance",
        "request_type": "request",
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "counter": next(_counter),
        "route_intersection_ids": ["montro", "lozan"],
        **over,
    }
    return message(
        "v2i_emergency_raw", {**sign(frame, KEY), "key_id": VEHICLE, "channel": "simulation"}
    )


def test_ingest_and_rest(client):
    asyncio.run(hub.handle(QUEUE_TOPIC, good_payload()))
    h = login(client)
    r = client.get("/intersections/lozan", headers=h)
    assert r.status_code == 200
    north = r.json()["approaches"]["N"]
    assert north["queue_length_m"] == 42.5  # longest lane of the approach
    assert north["occupancy_pct"] == 51.0  # mean of 0.61 and 0.41
    assert north["vehicle_counts"]["car"] == 9
    assert client.get("/metrics", headers=h).json()["messages_ingested"] >= 1
    assert client.get("/intersections/nope", headers=h).status_code == 404


def test_bad_payload_rejected():
    before = state.rejected_count
    asyncio.run(hub.handle(QUEUE_TOPIC, good_payload(intersection_id="atlantis")))
    asyncio.run(hub.handle(QUEUE_TOPIC, good_payload(lanes=[])))
    asyncio.run(hub.handle(QUEUE_TOPIC, b"not json"))
    # topic says montro, payload says lozan
    topic = f"{config.MQTT_TOPIC_PREFIX}/edge/montro/queue"
    asyncio.run(hub.handle(topic, good_payload()))
    asyncio.run(hub.handle("other/prefix/edge/lozan/queue", good_payload()))
    assert state.rejected_count == before + 5


def test_emergency_request_lifecycle(client, monkeypatch):
    monkeypatch.setitem(hub.verifier.keys, VEHICLE, KEY)
    h = login(client)
    asyncio.run(hub.handle(EMERGENCY_TOPIC, emergency_payload()))
    ems = client.get("/emergencies", headers=h).json()
    assert any(
        e["vehicle_id"] == "sim-ambulance-01" and e["next_intersections"][0] == "montro"
        for e in ems
    )
    asyncio.run(hub.handle(EMERGENCY_TOPIC, emergency_payload(request_type="cancel")))
    assert not any(
        e["vehicle_id"] == "sim-ambulance-01" for e in client.get("/emergencies", headers=h).json()
    )


def test_emergency_request_is_not_an_input():
    """Only signed frames start an emergency, not a message that claims to be verified."""
    before = state.rejected_count
    body = {
        "request_id": "0b7d3f52-1e44-4b8a-a1c9-5d2e7f9a1b30",
        "vehicle_id": VEHICLE,
        "vehicle_type": "ambulance",
        "request_type": "request",
        "channel": "simulation",
        "auth": {"verified": True, "method": "operator", "verified_by": "backend"},
    }
    topic = f"{config.MQTT_TOPIC_PREFIX}/emergency/request"
    asyncio.run(hub.handle(topic, message("emergency_request", body)))
    assert state.rejected_count == before + 1 and not state.emergencies


def test_route_recommend(client):
    h = login(client)
    body = {
        "routes": [
            {"id": "main", "link_ids": ["alsancak_konak_main"]},
            {"id": "alt", "link_ids": ["alsancak_alt_a", "alt_a_to_konak"]},
        ],
        "demand_vph": 1000,
    }
    r = client.post("/route/recommend", json=body, headers=h)
    assert r.status_code == 200
    out = r.json()
    assert out["ranked"][0]["travel_time_s"] <= out["ranked"][1]["travel_time_s"]
    assert "balanced_split_vph" in out
    bad = client.post(
        "/route/recommend", json={"routes": [{"id": "z", "link_ids": ["nope"]}]}, headers=h
    )
    assert bad.status_code == 422


# ---- login ----------------------------------------------------------------------------
def test_login_ok_and_me(client):
    r = client.post("/auth/login", json={"username": "op", "password": "oppw"})
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "operator" and body["token_type"] == "bearer" and body["expires_in"] > 0
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json() == {"username": "op", "role": "operator"}


def test_login_failures_do_not_reveal_which_part_was_wrong(client):
    wrong_pw = client.post("/auth/login", json={"username": "op", "password": "nope"})
    unknown = client.post("/auth/login", json={"username": "ghost", "password": "nope"})
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json() == unknown.json()


def test_login_validates_input(client):
    assert client.post("/auth/login", json={"username": "", "password": "x"}).status_code == 422
    assert client.post("/auth/login", json={"username": "op"}).status_code == 422


def test_login_rate_limit_locks_out_after_repeated_failures(client):
    for _ in range(config.LOGIN_MAX_FAILS):
        assert (
            client.post("/auth/login", json={"username": "op", "password": "bad"}).status_code
            == 401
        )
    locked = client.post(
        "/auth/login", json={"username": "op", "password": "oppw"}
    )  # even the right password
    assert locked.status_code == 429 and "Retry-After" in locked.headers
    # a different account from the same IP is still allowed
    assert (
        client.post("/auth/login", json={"username": "admin", "password": "adminpw"}).status_code
        == 200
    )


# ---- protected endpoints ------------------------------------------------------------
def test_protected_endpoints_need_a_token(client):
    assert client.get("/health").status_code == 200  # public
    for path in ("/intersections", "/emergencies", "/metrics", "/links", "/auth/me"):
        r = client.get(path)
        assert r.status_code == 401, path
        assert r.headers["WWW-Authenticate"] == "Bearer"
    assert client.post("/route/recommend", json={"routes": []}).status_code == 401
    assert client.post("/auth/ws-ticket").status_code == 401


def test_bad_expired_and_forged_tokens_are_rejected(client):
    def get(token):
        return client.get("/metrics", headers={"Authorization": f"Bearer {token}"})

    assert get("garbage").status_code == 401
    expired, _ = auth.create_token(auth.User("op", "operator"), ttl_s=-10)
    r = get(expired)
    assert r.status_code == 401 and "expired" in r.json()["detail"]
    forged = jwt.encode(
        {"sub": "op", "role": "admin", "exp": 9999999999},
        "a-different-secret-that-is-long-enough-123",
        algorithm="HS256",
    )
    assert get(forged).status_code == 401
    unsigned = jwt.encode({"sub": "op", "role": "admin", "exp": 9999999999}, None, algorithm="none")
    assert get(unsigned).status_code == 401
    bad_role, _ = auth.create_token(auth.User("op", "superuser"))
    assert get(bad_role).status_code == 401


def test_only_admin_can_change_links(client):
    link = {"id": "alsancak_alt_a", "t0_s": 200, "capacity_vph": 950, "volume_vph": 200}
    op = client.put("/links/alsancak_alt_a", json=link, headers=login(client, "op", "oppw"))
    assert op.status_code == 403
    ad = client.put("/links/alsancak_alt_a", json=link, headers=login(client, "admin", "adminpw"))
    assert ad.status_code == 200 and ad.json()["capacity_vph"] == 950


def test_auth_can_be_disabled_for_local_experiments(client, monkeypatch):
    monkeypatch.setattr(config, "AUTH_ENABLED", False)
    assert client.get("/metrics").status_code == 200


# ---- websocket tickets ----------------------------------------------------------------------
def test_websocket_requires_a_valid_one_time_ticket(client):
    for url in ("/ws", "/ws?ticket=bogus"):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(url):
                pass

    h = login(client)
    ticket = client.post("/auth/ws-ticket", headers=h).json()["ticket"]
    with client.websocket_connect(f"/ws?ticket={ticket}") as ws:
        assert ws.receive_json()["type"] == "snapshot"
    with pytest.raises(WebSocketDisconnect):  # tickets are single use
        with client.websocket_connect(f"/ws?ticket={ticket}"):
            pass


def test_expired_ticket_is_rejected(client):
    ticket = auth.issue_ticket(auth.User("op", "operator"))
    user, _ = auth._tickets[ticket]
    auth._tickets[ticket] = (user, 0.0)  # force its expiry into the past
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws?ticket={ticket}"):
            pass


# ---- user store -----------------------------------------------------------------------------
def test_user_store_rejects_malformed_spec():
    with pytest.raises(ValueError):
        auth.UserStore("alice:pw")  # missing role
    with pytest.raises(ValueError):
        auth.UserStore("alice:pw:superuser")  # unknown role
    assert auth.UserStore("a:b:admin").verify("a", "b") is not None
    assert auth.UserStore("a:b:admin").verify("a", "c") is None
