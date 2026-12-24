"""Firebase ID-token login: signed with a throwaway RSA key, Google's key fetch replaced."""

import os
import time

os.environ["MQTT_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "false"
os.environ["AUTH_ENABLED"] = "true"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["AUTH_USERS"] = "admin:adminpw:admin"

import jwt
import pytest
from app import auth, config, firebase_auth
from app.main import app
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

PROJECT = "izmir-corridor-test"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(autouse=True)
def _firebase(monkeypatch):
    auth.reset_rate_limits()
    monkeypatch.setattr(config, "FIREBASE_PROJECT_ID", PROJECT)
    users = "Ops@Example.com:operator;view@example.com:viewer"
    monkeypatch.setattr(config, "FIREBASE_USERS", users)
    monkeypatch.setattr(firebase_auth, "_signing_key", lambda token: KEY.public_key())
    yield
    auth.reset_rate_limits()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def id_token(**over):
    now = int(time.time())
    claims = {
        "iss": f"https://securetoken.google.com/{PROJECT}",
        "aud": PROJECT,
        "sub": "uid-123",
        "iat": now - 5,
        "auth_time": now - 5,
        "exp": now + 3600,
        "email": "ops@example.com",
        "email_verified": True,
    }
    claims.update(over)
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, KEY, algorithm="RS256")


def exchange(c, token):
    return c.post("/api/v1/auth/firebase", json={"id_token": token})


def test_allowlisted_verified_user_gets_a_backend_token(client):
    r = exchange(client, id_token())
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["username"], body["role"]) == ("ops@example.com", "operator")
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).json()["role"] == "operator"
    assert client.get("/api/v1/metrics", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/ws-ticket", headers=headers).status_code == 200


def test_viewer_role_cannot_use_operator_endpoints(client):
    token = exchange(client, id_token(email="view@example.com")).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/intersections", headers=headers).status_code == 200
    body = {"routes": [{"id": "a", "link_ids": ["cankaya_link"]}]}
    assert client.post("/api/v1/route/recommend", json=body, headers=headers).status_code == 403


@pytest.mark.parametrize(
    ("over", "status"),
    [
        ({"email": "stranger@example.com"}, 403),  # signed up in Firebase, not on the allowlist
        ({"email_verified": False}, 403),
        ({"email": None}, 403),
        ({"aud": "other-project"}, 401),
        ({"iss": "https://securetoken.google.com/other"}, 401),
        ({"exp": int(time.time()) - 3600}, 401),
        ({"sub": ""}, 401),
        ({"auth_time": int(time.time()) + 3600}, 401),
    ],
)
def test_refused_tokens(client, over, status):
    assert exchange(client, id_token(**over)).status_code == status


def test_forged_signature_is_refused(client):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode(
        {
            "iss": f"https://securetoken.google.com/{PROJECT}",
            "aud": PROJECT,
            "sub": "x",
            "iat": int(time.time()),
            "exp": int(time.time()) + 60,
            "email": "ops@example.com",
            "email_verified": True,
        },
        other,
        algorithm="RS256",
    )
    assert exchange(client, forged).status_code == 401
    assert exchange(client, "not-a-token-not-a-token").status_code == 401


def test_hs256_token_is_not_accepted(client):
    hs = jwt.encode({"sub": "x", "aud": PROJECT, "exp": int(time.time()) + 60}, "k" * 40, "HS256")
    assert exchange(client, hs).status_code == 401


def test_disabled_by_default(client, monkeypatch):
    monkeypatch.setattr(config, "FIREBASE_PROJECT_ID", "")
    assert exchange(client, id_token()).status_code == 404


def test_repeated_failures_are_rate_limited(client):
    for _ in range(config.LOGIN_MAX_FAILS):
        assert exchange(client, id_token(email="stranger@example.com")).status_code == 403
    assert exchange(client, id_token()).status_code == 429


def test_parse_users():
    assert firebase_auth.parse_users("A@b.co:admin; ") == {"a@b.co": "admin"}
    for bad in ("a@b.co", "a@b.co:root", "nomail:admin"):
        with pytest.raises(ValueError):
            firebase_auth.parse_users(bad)
