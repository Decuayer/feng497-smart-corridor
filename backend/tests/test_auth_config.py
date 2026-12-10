"""Fail-closed start-up rules, the .env generator and the Compose wiring of the credentials."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from app import auth

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
SECRET = "s" * auth.MIN_SECRET_LEN
USERS = "ayse:long-password:admin"

sys.path.insert(0, str(ROOT / "scripts"))
import init_env  # noqa: E402


@pytest.mark.parametrize(
    "users, secret, auth_enabled, expected",
    [
        ("", SECRET, True, "AUTH_USERS"),
        (USERS, "", True, "JWT_SECRET"),
        (USERS, "short", True, "JWT_SECRET"),
        (USERS, SECRET, False, "AUTH_ENABLED"),
    ],
)
def test_refuses_unsafe_settings_outside_demo_mode(users, secret, auth_enabled, expected):
    with pytest.raises(auth.ConfigError, match=expected):
        auth.load_credentials(users, secret, auth_enabled, demo_mode=False)


def test_real_settings_do_not_add_demo_users():
    for demo in (False, True):
        store, secret = auth.load_credentials(USERS, SECRET, True, demo_mode=demo)
        assert secret == SECRET and len(store) == 1
        assert store.verify("ayse", "long-password").role == "admin"
        assert store.verify("admin", "admin123") is None


def test_demo_mode_allows_demo_users_with_a_warning(caplog):
    store, secret = auth.load_credentials("", "", True, demo_mode=True)
    assert store.verify("admin", "admin123").role == "admin"
    assert len(secret) >= auth.MIN_SECRET_LEN
    assert "DEMO_MODE" in caplog.text and "public DEMO credentials" in caplog.text


def _import_app(**env):
    clean = {k: v for k, v in os.environ.items() if k not in ("AUTH_USERS", "JWT_SECRET")}
    return subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=BACKEND,
        env={**clean, "AUTH_ENABLED": "true", "MQTT_ENABLED": "false", **env},
        capture_output=True,
        text=True,
    )


def test_app_process_does_not_start_unconfigured():
    r = _import_app(DEMO_MODE="false")
    assert r.returncode != 0 and "AUTH_USERS is not set" in r.stderr
    r = _import_app(DEMO_MODE="true")
    assert r.returncode == 0, r.stderr
    assert "WARNING:auth:DEMO_MODE=true" in r.stderr


# ---- scripts/init_env.py -----------------------------------------------------------------
def test_init_env_fills_only_empty_secrets(tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text("JWT_SECRET=keep-me\nAUTH_USERS=\nOTHER=1\n", encoding="utf-8")
    assert init_env.main(["--env", str(env)]) == 0
    values = dict(line.split("=", 1) for line in env.read_text(encoding="utf-8").splitlines())
    assert values["JWT_SECRET"] == "keep-me" and values["OTHER"] == "1"
    assert len(auth.UserStore(values["AUTH_USERS"])) == 2
    passwords = [v for k, v in values.items() if k.startswith("MQTT_")]
    assert len(passwords) == len(set(passwords)) == 6 and all(passwords)
    assert not any(p in capsys.readouterr().out for p in passwords)  # nothing is printed
    before = env.read_text(encoding="utf-8")
    init_env.main(["--env", str(env)])
    assert env.read_text(encoding="utf-8") == before


def test_init_env_output_is_accepted_by_the_backend():
    text, done = init_env.fill((ROOT / ".env.example").read_text(encoding="utf-8"))
    values = dict(re.findall(r"^([A-Z_]+)=(.*)$", text, re.MULTILINE))
    assert set(done) == set(init_env.GENERATORS)
    auth.load_credentials(values["AUTH_USERS"], values["JWT_SECRET"], True, demo_mode=False)


# ---- docker-compose.yml ----------------------------------------------------------------------
def test_compose_requires_credentials_and_publishes_only_on_localhost():
    text = (BACKEND / "docker-compose.yml").read_text(encoding="utf-8")
    for key in ("JWT_SECRET", "AUTH_USERS", "MQTT_BACKEND_PASSWORD"):
        assert re.search(rf"\$\{{{key}:\?", text), f"{key} must be required"
        assert f"${{{key}:-" not in text
    ports = re.findall(r'^\s+- "(\S+:\d+:\d+)"', text, re.MULTILINE)
    assert len(ports) == 3
    assert all(p.startswith(("127.0.0.1:", "${BIND_ADDR:-127.0.0.1}:")) for p in ports)
