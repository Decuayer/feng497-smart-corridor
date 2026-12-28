"""Versioned API, roles, sign-out, CORS and the operations endpoints."""

import pytest
from app import auth, config
from app.main import app, state
from fastapi.testclient import TestClient

V1 = "/api/v1"


@pytest.fixture()
def client():
    auth.reset_rate_limits()
    with TestClient(app) as c:
        yield c


def bearer(role: str) -> dict:
    token, _ = auth.create_token(auth.User(role, role))
    return {"Authorization": f"Bearer {token}"}


def test_versioned_paths_are_documented_and_old_ones_still_work(client):
    h = bearer("viewer")
    assert client.get(f"{V1}/metrics", headers=h).status_code == 200
    assert client.get("/metrics", headers=h).status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert f"{V1}/auth/login" in paths
    assert all(p.startswith(V1) or p in ("/health", "/ready") for p in paths)


def test_every_versioned_endpoint_except_login_needs_a_token(client):
    for path, methods in client.get("/openapi.json").json()["paths"].items():
        if not path.startswith(V1) or path in (f"{V1}/auth/login", f"{V1}/auth/firebase"):
            continue
        for method in methods:
            url = path.replace("{iid}", "lozan").replace("{link_id}", "x")
            assert client.request(method, url).status_code == 401, (method, path)


ROUTE = {"routes": [{"id": "main", "link_ids": ["alsancak_konak_main"]}]}
LINK = {"id": "alsancak_alt_a", "t0_s": 200, "capacity_vph": 900, "volume_vph": 200}


@pytest.mark.parametrize(
    "role, read, recommend, change", [("viewer", 200, 403, 403), ("operator", 200, 200, 403),
                                      ("admin", 200, 200, 200)]
)  # fmt: skip
def test_role_permissions(client, role, read, recommend, change):
    h = bearer(role)
    assert client.get(f"{V1}/intersections", headers=h).status_code == read
    r = client.post(f"{V1}/route/recommend", json=ROUTE, headers=h)
    assert r.status_code == recommend
    assert client.put(f"{V1}/links/{LINK['id']}", json=LINK, headers=h).status_code == change


def test_logout_revokes_only_that_token(client):
    one, two = bearer("operator"), bearer("operator")
    assert client.post(f"{V1}/auth/logout", headers=one).status_code == 204
    r = client.get(f"{V1}/auth/me", headers=one)
    assert r.status_code == 401 and "revoked" in r.json()["detail"]
    assert client.get(f"{V1}/auth/me", headers=two).status_code == 200


def test_readiness_follows_the_broker(client, monkeypatch):
    assert client.get("/ready").json() == {"ready": True, "checks": {"mqtt": "disabled"}}
    monkeypatch.setattr(config, "MQTT_ENABLED", True)
    monkeypatch.setattr(state, "mqtt_connected", False)
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200
    monkeypatch.setattr(state, "mqtt_connected", True)
    assert client.get("/ready").status_code == 200


def test_prometheus_metrics(client):
    text = client.get("/prometheus").text
    assert "# TYPE corridor_messages_rejected_total counter" in text
    for line in text.splitlines():
        if not line.startswith("#"):
            name, value = line.split()
            assert name.startswith("corridor_") and float(value) >= 0


def test_cors_allows_only_configured_origins(client):
    def preflight(origin):
        h = {"Origin": origin, "Access-Control-Request-Method": "GET"}
        return client.options(f"{V1}/metrics", headers=h).headers.get("access-control-allow-origin")

    assert preflight("http://localhost:3000") == "http://localhost:3000"
    assert preflight("http://evil.example") is None
