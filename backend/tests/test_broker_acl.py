"""Broker accounts and topic ACL.

The static test always runs. The `docker` test starts the real broker image with our entrypoint;
it is skipped when Docker is not available.
"""

import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest

MQTT_DIR = Path(__file__).resolve().parents[1] / "mqtt"
PREFIX = "izmir/corridor/v1"


def _rules() -> dict[str, list[tuple[str, str]]]:
    rules: dict[str, list[tuple[str, str]]] = {}
    user = None
    for line in (MQTT_DIR / "acl.template").read_text(encoding="utf-8").splitlines():
        if line.startswith("user "):
            user = line.split()[1]
            rules[user] = []
        elif line.startswith("topic "):
            assert user, "a rule before the first `user` would apply to anonymous clients"
            _, access, topic = line.split()
            rules[user].append((access, topic.removeprefix("@PREFIX@/")))
    return rules


def _writers(topic: str) -> set[str]:
    return {u for u, rs in _rules().items() for a, t in rs if "write" in a and t == topic}


def test_acl_write_rights():
    assert _writers("control/+/signal_command") == {"backend"}
    assert _writers("ai/+/signal_command") == {"ai"}
    assert _writers("control/+/state") == {"controller"}
    assert _writers("emergency/request") == {"backend"}
    assert _writers("v2i/emergency/raw") == {"v2i", "simulator"}
    assert _writers("backend/status") == {"backend"}
    assert _writers("ai/control") == {"backend"}  # DRAFT, ADR 0009
    assert _writers("ai/metrics") == {"ai"}  # DRAFT, ADR 0011
    assert not any(t.startswith("#") for rs in _rules().values() for _, t in rs)


CAMERA_TOPICS = ("edge/cameras/+/observation", "edge/cameras/+/health")


def test_simulator_writes_only_its_fake_device_topics():
    """DRAFT: the fake camera may write the two camera topics, and nothing else was added."""
    writes = {t for a, t in _rules()["simulator"] if "write" in a}
    assert writes == {
        "edge/+/queue",
        "edge/+/status",
        "v2i/emergency/raw",
        *CAMERA_TOPICS,
    }
    assert not any("read" in a for a, _ in _rules()["simulator"])


def test_only_the_backend_reads_camera_topics():
    """Observability only: the AI and the controllers never receive camera data."""
    for topic in CAMERA_TOPICS:
        assert _writers(topic) == {"edge", "simulator"}
        readers = {u for u, rs in _rules().items() for a, t in rs if "read" in a and t == topic}
        assert readers == {"backend"}


def test_broker_config_denies_anonymous_clients():
    conf = (MQTT_DIR / "mosquitto.conf").read_text(encoding="utf-8")
    assert re.search(r"^allow_anonymous false$", conf, re.MULTILINE)
    assert not re.search(r"^allow_anonymous true$", conf, re.MULTILINE)


# ---- against the real broker -------------------------------------------------------------------
def _docker_ok() -> bool:
    return (
        shutil.which("docker") is not None
        and subprocess.run(["docker", "info"], capture_output=True).returncode == 0
    )


@pytest.fixture(scope="module")
def broker():
    if not _docker_ok():
        pytest.skip("Docker is not available")
    cmd = ["docker", "run", "-d", "--rm", "-p", "127.0.0.1::1883"]
    for user in ("BACKEND", "AI", "CONTROLLER", "SIMULATOR"):  # no EDGE on purpose
        cmd += ["-e", f"MQTT_{user}_PASSWORD=pw-{user.lower()}"]
    for name in ("mosquitto.conf", "acl.template", "docker-entrypoint.sh"):
        cmd += ["-v", f"{MQTT_DIR / name}:/mosquitto/config/{name}:ro"]
    cmd += ["--entrypoint", "sh", "eclipse-mosquitto:2", "/mosquitto/config/docker-entrypoint.sh"]
    cid = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
    try:
        out = subprocess.run(
            ["docker", "port", cid, "1883/tcp"], capture_output=True, text=True, check=True
        ).stdout
        port = int(out.split(":")[-1])
        for _ in range(50):
            if _connect(port, "backend", "pw-backend") == 0:
                break
            time.sleep(0.2)
        yield port
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True)


def _connect(port, user=None, password=None):
    """MQTT CONNACK code (0 = accepted), or None when there was no answer."""
    done, result = threading.Event(), []
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if user:
        c.username_pw_set(user, password)
    c.on_connect = lambda *a: (result.append(a[3].value), done.set())
    try:
        c.connect("127.0.0.1", port)
    except OSError:
        return None
    c.loop_start()
    done.wait(3)
    c.disconnect()
    c.loop_stop()
    return result[0] if result else None


def _delivered(port, user, topic, reader) -> bool:
    """Publish as `user` and report whether `reader` receives it."""
    ready, got = threading.Event(), threading.Event()
    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    sub.username_pw_set(reader, f"pw-{reader}")
    sub.on_connect = lambda c, *a: c.subscribe(f"{PREFIX}/{topic}", qos=1)
    sub.on_subscribe = lambda *a: ready.set()
    sub.on_message = lambda *a: got.set()
    sub.connect("127.0.0.1", port)
    sub.loop_start()
    pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    pub.username_pw_set(user, f"pw-{user}")
    pub.connect("127.0.0.1", port)
    pub.loop_start()
    try:
        assert ready.wait(5)
        pub.publish(f"{PREFIX}/{topic}", "{}", qos=1).wait_for_publish(5)
        return got.wait(1.5)
    finally:
        for c in (pub, sub):
            c.disconnect()
            c.loop_stop()


@pytest.mark.docker
def test_broker_rejects_anonymous_wrong_and_disabled_accounts(broker):
    assert _connect(broker, "backend", "pw-backend") == 0
    assert _connect(broker) not in (0, None)
    assert _connect(broker, "backend", "wrong") not in (0, None)
    assert _connect(broker, "edge", "") not in (0, None)  # no password set -> no account


@pytest.mark.docker
def test_broker_enforces_the_acl(broker):
    control = "control/lozan/signal_command"
    assert _delivered(broker, "backend", control, reader="controller")
    assert not _delivered(broker, "ai", control, reader="controller")
    assert not _delivered(broker, "simulator", control, reader="controller")
    assert _delivered(broker, "ai", "ai/lozan/signal_command", reader="backend")
    assert _delivered(broker, "backend", "emergency/request", reader="ai")
    assert not _delivered(broker, "controller", "emergency/request", reader="ai")
    assert not _delivered(broker, "simulator", "emergency/request", reader="ai")
    assert _delivered(broker, "simulator", "v2i/emergency/raw", reader="backend")
    assert _delivered(broker, "backend", "backend/status", reader="controller")


@pytest.mark.docker
def test_broker_lets_the_simulator_write_camera_topics_only(broker):
    camera = "edge/cameras/tekel-meydani/observation"
    assert _delivered(broker, "simulator", camera, reader="backend")
    assert _delivered(broker, "simulator", "edge/cameras/tekel-meydani/health", reader="backend")
    assert not _delivered(broker, "simulator", camera, reader="ai")  # the AI never reads them
    assert not _delivered(broker, "simulator", "ai/lozan/signal_command", reader="backend")
    assert not _delivered(broker, "simulator", "logs/backend", reader="ai")
    assert not _delivered(broker, "simulator", "control/lozan/signal_command", reader="controller")
