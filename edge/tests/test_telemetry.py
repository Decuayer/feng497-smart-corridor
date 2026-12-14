import json
import shutil
import socket
import subprocess
import time
from datetime import datetime, timezone

import numpy as np
import pytest
from jsonschema import Draft202012Validator

from corridor_edge import paths
from corridor_edge.cameras.registry import load_registry
from corridor_edge.detect.classes import ClassMap
from corridor_edge.detect.detector import Detection, ModelSettings, StubDetector
from corridor_edge.health.machine import Change, HealthMachine, HealthSettings, State
from corridor_edge.ingest.slots import Frame
from corridor_edge.telemetry.messages import Messages, topic, validate
from corridor_edge.telemetry.sinks import JsonlSink, MqttSettings, MqttSink, Sinks

PREFIX = "izmir/corridor/v1"


@pytest.fixture(scope="module")
def messages():
    registry = load_registry(paths.REGISTRY)
    groups = {"tekel-meydani": ["tekel-meydani"], "2-kordon": ["2-kordon"]}
    classes = ClassMap.load(paths.CLASS_MAP)
    return Messages(registry.by_id(), groups, classes, StubDetector(), ModelSettings(kind="stub"))


def observation(messages, camera_id="tekel-meydani"):
    frame = Frame(camera_id, datetime.now(timezone.utc), time.monotonic(), 1, np.zeros((4, 4, 3)))
    found = [Detection("car", 0.9, (1, 2, 3, 4)), Detection("bus", 0.5, (5, 6, 7, 8))]
    return messages.observation(frame, found, 12.34, HealthMachine(camera_id, HealthSettings()))


def test_observation_is_valid_and_honest(messages):
    message = observation(messages)
    validate(message)
    payload = message["payload"]
    assert payload["source"] == "live_izum"
    assert payload["counts_by_class"]["car"] == 1
    assert payload["counts_by_class"]["ambulance"] is None
    assert payload["model"]["supports"] == ["car", "bus", "light_commercial", "motorcycle"]
    assert payload["intersection"]["relation"] == "own"
    assert payload["intersection"]["needs_manual_verification"] is False  # verified 2026-12-14
    assert topic(PREFIX, message) == f"{PREFIX}/edge/cameras/tekel-meydani/observation"


def test_messages_follow_the_shared_v02_contract(messages):
    """The schemas live in shared/contracts (one source of truth), not in edge/."""
    shared = paths.REPO / "shared" / "contracts" / "schemas" / "v0.2"
    assert paths.CONTRACT_SCHEMAS == shared
    assert not (paths.EDGE / "contracts" / "camera_observation.schema.json").exists()
    message = observation(messages)
    assert message["schema_version"] == "0.2.0"
    assert message["synthetic"] is False and message["payload"]["source"] == "live_izum"
    for name, data in (("envelope", message), ("camera_observation", message["payload"])):
        schema = json.loads((shared / f"{name}.schema.json").read_text(encoding="utf-8"))
        assert not list(Draft202012Validator(schema).iter_errors(data))


def test_synthetic_messages_say_so(messages):
    fake = Messages(
        messages.cameras, messages.groups, messages.classes, StubDetector(),
        ModelSettings(kind="stub"), synthetic=True,
    )  # fmt: skip
    message = observation(fake)
    validate(message)
    assert message["synthetic"] is True and message["payload"]["source"] == "synthetic"
    change = Change("tekel-meydani", State.ONLINE, State.OFFLINE, "eof")
    health = fake.health(change, HealthMachine("tekel-meydani", HealthSettings()))
    validate(health)
    assert health["synthetic"] is True and health["payload"]["source"] == "synthetic"


def test_only_camera_messages_are_validated(messages):
    message = observation(messages)
    message["type"] = "queue_telemetry"
    with pytest.raises(ValueError, match="not a camera message"):
        validate(message)


def test_health_message_is_valid(messages):
    change = Change("tekel-meydani", State.STARTING, State.ONLINE, None)
    message = messages.health(change, HealthMachine("tekel-meydani", HealthSettings()))
    validate(message)
    assert topic(PREFIX, message).endswith("/edge/cameras/tekel-meydani/health")


def test_invalid_messages_are_reported(messages):
    message = observation(messages)
    message["payload"]["counts_by_class"]["ambulance"] = -1
    message["payload"]["lanes"] = [{"count": 1}]
    with pytest.raises(ValueError, match="ambulance.*lanes|lanes.*ambulance"):
        validate(message)


def test_jsonl_one_file_per_day(tmp_path, messages):
    sink = JsonlSink(tmp_path)
    a, b = observation(messages), observation(messages)
    b["timestamp"] = "2030-01-02T00:00:00.000Z"
    for m in (a, b, a):
        sink.send(m)
    sink.close()
    files = sorted(p.name for p in tmp_path.iterdir())
    assert files == sorted({a["timestamp"][:10] + ".jsonl", "2030-01-02.jsonl"})
    assert len((tmp_path / files[0]).read_text().splitlines()) in (1, 2)


def test_mqtt_settings_from_env():
    env = {"EDGE_MQTT_HOST": "broker", "EDGE_MQTT_PORT": "8883", "EDGE_MQTT_TLS": "true",
           "EDGE_MQTT_PASSWORD": "secret"}  # fmt: skip
    settings = MqttSettings.from_env(env)
    assert (settings.host, settings.port, settings.tls) == ("broker", 8883, True)
    assert "secret" not in repr(settings)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_unreachable_broker_never_stops_the_other_sinks(tmp_path, messages):
    mqtt = MqttSink(MqttSettings(port=free_port()))
    jsonl = JsonlSink(tmp_path)
    sinks = Sinks([mqtt, jsonl])
    for _ in range(5):
        sinks.send(observation(messages))
    sinks.close()
    assert (mqtt.published, mqtt.dropped, jsonl.written, sinks.failures) == (0, 5, 5, 0)


def test_queue_topics_are_refused(messages):
    mqtt = MqttSink(MqttSettings(port=free_port(), topic_prefix="x/edge/alsancak/queue#"))
    mqtt.send(observation(messages))
    mqtt.close()
    assert mqtt.refused == 1


@pytest.fixture
def broker(tmp_path):
    binary = shutil.which("mosquitto") or shutil.which("/opt/homebrew/sbin/mosquitto")
    if not binary:
        pytest.skip("mosquitto is not installed")
    port = free_port()
    conf = tmp_path / "mosquitto.conf"
    conf.write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n")
    process = subprocess.Popen([binary, "-c", str(conf)], stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.1).close()
            break
        except OSError:
            time.sleep(0.1)
    yield port
    process.terminate()
    process.wait(5)


def test_publishes_to_a_real_mosquitto(broker, messages):
    import paho.mqtt.client as mqtt

    got = []
    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    sub.on_message = lambda c, u, m: got.append((m.topic, m.retain, json.loads(m.payload)))
    sub.connect("127.0.0.1", broker)
    sub.subscribe(f"{PREFIX}/edge/cameras/#", qos=1)
    sub.loop_start()
    sink = MqttSink(MqttSettings(port=broker))
    for _ in range(50):
        if sink.connected:
            break
        time.sleep(0.1)
    sink.send(observation(messages))
    change = Change("tekel-meydani", State.ONLINE, State.FROZEN, "frozen")
    sink.send(messages.health(change, HealthMachine("tekel-meydani", HealthSettings())))
    for _ in range(50):
        if len(got) == 2:
            break
        time.sleep(0.1)
    sink.close()
    sub.loop_stop()
    assert [t.rsplit("/", 1)[1] for t, _, _ in got] == ["observation", "health"]
    for _, _, message in got:
        validate(message)
    # health is retained: a late subscriber sees the last state at once
    late = []
    sub2 = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    sub2.on_message = lambda c, u, m: late.append((m.topic, m.retain))
    sub2.connect("127.0.0.1", broker)
    sub2.subscribe(f"{PREFIX}/edge/cameras/#")
    sub2.loop_start()
    time.sleep(0.5)
    sub2.loop_stop()
    assert late == [(f"{PREFIX}/edge/cameras/tekel-meydani/health", True)]
