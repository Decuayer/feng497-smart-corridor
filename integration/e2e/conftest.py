"""End-to-end tests against the running demo stack (see integration/README.md).

They use the system from outside, like an operator and the devices: REST, WebSocket and MQTT with
the logins from .env. Nothing is imported from backend/ or ai/.
"""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "integration"))

from testbench.link import Link, environment, file_values  # noqa: E402

API = os.getenv("E2E_API", "http://localhost:8000")
DASHBOARD_URL = os.getenv("E2E_DASHBOARD", "http://localhost:3000/")

ENV_FILE = Path(os.getenv("E2E_ENV_FILE", ROOT / ".env"))


def pytest_collection_modifyitems(items):
    # The test that stops the backend goes last: its logs are in memory only.
    items.sort(key=lambda item: "outage" in item.name)


def wait_for(check, timeout_s, what):
    """The first true result of ``check``."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.5)
    pytest.fail(f"timeout after {timeout_s} s: {what}")


def compose(*args):
    # E2E_PROJECT: compose project of the stack under test (unset: the demo's own name)
    project = ["-p", os.environ["E2E_PROJECT"]] if os.getenv("E2E_PROJECT") else []
    cmd = ["docker", "compose", *project, "--env-file", str(ENV_FILE), "--profile", "demo", *args]
    subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True)


class Api:
    def __init__(self, env, role=None):
        """Logged in as the first user of AUTH_USERS, or the first one with `role`."""
        users = [u.split(":") for u in env["AUTH_USERS"].split(";")]
        name, password, _role = next(u for u in users if role in (None, u[2]))
        self.token = None
        self.token = self.post("/auth/login", {"username": name, "password": password})[
            "access_token"
        ]

    def _call(self, path, body=None, method="GET"):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(f"{API}/api/v1{path}", data, headers, method=method)
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)

    def get(self, path):
        return self._call(path)

    def post(self, path, body=None):
        return self._call(path, body or {}, "POST")


def backend_ready():
    try:
        with urllib.request.urlopen(f"{API}/ready", timeout=3) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


@pytest.fixture(scope="session")
def env():
    if not ENV_FILE.exists():
        pytest.exit(f"{ENV_FILE} is missing: run `python scripts/init_env.py`", returncode=2)
    if not backend_ready():
        pytest.exit("the stack is not running: docker compose --profile demo up -d", returncode=2)
    env = dict(environment(ENV_FILE))
    # tests/conftest.py puts made-up keys into the environment when both suites run together;
    # the running stack has the keys of the file
    env["V2I_KEYS"] = file_values(ENV_FILE)["V2I_KEYS"]
    # a stack on other ports (scripts/demo.sh, DEMO_MQTT_PORT): the broker is published there
    port = os.getenv("DEMO_MQTT_PORT") or env.get("DEMO_MQTT_PORT")
    if port:
        env["MQTT_PORT"] = port
    return env


@pytest.fixture(scope="session")
def api(env):
    api = Api(env)
    wait_for(lambda: len(api.get("/signals")) >= 6, 120, "commands for the six pilots")
    return api


@pytest.fixture()
def mqtt(env):
    """Connect with a broker account of the stack."""
    links = []

    def connect(account, *subscriptions):
        link = Link(env, account, subscriptions=subscriptions).start()
        links.append(link)
        wait_for(lambda: link.connected, 10, f"broker login as {account}")
        time.sleep(0.5)  # subscriptions are confirmed, retained messages have arrived
        return link

    yield connect
    for link in links:
        link.stop()
