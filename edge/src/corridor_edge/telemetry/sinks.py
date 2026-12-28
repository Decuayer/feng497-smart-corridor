"""Where messages go. A sink never raises into the pipeline: it logs and counts instead."""

import json
import logging
import os
import re
import socket
import ssl
import sys
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from .messages import jsonl_path, topic

log = logging.getLogger("corridor_edge.telemetry")

# Only the DRAFT edge-camera topics: never edge/{intersection_id}/queue (decided 2026-12-11).
ALLOWED_TOPIC = re.compile(r"^[^#+]+/edge/cameras/[a-z0-9]+(-[a-z0-9]+)*/(observation|health)$")


class Sink(Protocol):
    def send(self, message: dict) -> None: ...
    def close(self) -> None: ...


class JsonlSink:
    """One file per UTC day: <dir>/<YYYY-MM-DD>.jsonl."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._path: Path | None = None
        self._file = None
        self.written = 0

    def send(self, message: dict) -> None:
        path = jsonl_path(self.directory, message)
        if path != self._path:
            self.close()
            path.parent.mkdir(parents=True, exist_ok=True)
            self._file, self._path = path.open("a", encoding="utf-8"), path
        self._file.write(json.dumps(message, ensure_ascii=False) + "\n")
        self._file.flush()
        self.written += 1

    def close(self) -> None:
        if self._file:
            self._file.close()
            self._file = self._path = None


class StdoutSink:
    def send(self, message: dict) -> None:
        print(json.dumps(message, ensure_ascii=False), file=sys.stdout, flush=True)

    def close(self) -> None:
        pass


class MqttSettings(BaseModel):
    """From the environment (EDGE_MQTT_*), never from a committed file."""

    model_config = ConfigDict(extra="forbid")

    host: str = "127.0.0.1"
    port: int = Field(1883, ge=1, le=65535)
    username: str | None = None
    password: str | None = Field(None, repr=False)
    tls: bool = False
    topic_prefix: str = "izmir/corridor/v1"

    @classmethod
    def from_env(cls, environ=os.environ) -> "MqttSettings":
        values = {
            key: environ[f"EDGE_MQTT_{key.upper()}"]
            for key in cls.model_fields
            if environ.get(f"EDGE_MQTT_{key.upper()}")
        }
        if "tls" in values:
            values["tls"] = values["tls"].lower() in ("1", "true", "yes")
        return cls.model_validate(values)


class MqttSink:
    """paho-mqtt v2 in its own network thread. Reconnects by itself (1 s to 60 s); while the
    broker is away, observations are dropped (counted) and the other sinks carry on."""

    QOS = {"camera_observation": 0, "camera_health": 1}

    def __init__(self, settings: MqttSettings) -> None:
        import paho.mqtt.client as mqtt

        self.settings = settings
        self.published = self.dropped = self.refused = 0
        self.connected = False
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=f"corridor-edge-{socket.gethostname()}"[:64]
        )
        if settings.username:
            self.client.username_pw_set(settings.username, settings.password)
        if settings.tls:
            self.client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
        self.client.reconnect_delay_set(1, 60)
        self.client.max_queued_messages_set(1000)  # health (QoS 1) while disconnected
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.connect_async(settings.host, settings.port, keepalive=30)
        self.client.loop_start()

    def _on_connect(self, client, userdata, flags, reason, properties) -> None:
        self.connected = not reason.is_failure
        log.info("mqtt %s:%s: %s", self.settings.host, self.settings.port, reason)

    def _on_disconnect(self, client, userdata, flags, reason, properties) -> None:
        if self.connected:
            log.warning("mqtt disconnected (%s); reconnecting", reason)
        self.connected = False

    def send(self, message: dict) -> None:
        name = topic(self.settings.topic_prefix, message)
        if not ALLOWED_TOPIC.match(name):
            self.refused += 1
            log.error("refused to publish to %s", name)
            return
        qos = self.QOS[message["type"]]
        if qos == 0 and not self.connected:
            self.dropped += 1
            return
        info = self.client.publish(
            name, json.dumps(message, ensure_ascii=False), qos=qos, retain=qos == 1
        )
        if info.rc == 0:
            self.published += 1
        else:
            self.dropped += 1

    def close(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()


class Sinks:
    def __init__(self, sinks: list[Sink]) -> None:
        self.sinks = sinks
        self.failures = 0

    def send(self, message: dict) -> None:
        for sink in self.sinks:
            try:
                sink.send(message)
            except Exception:
                self.failures += 1
                log.exception("%s failed", type(sink).__name__)

    def close(self) -> None:
        for sink in self.sinks:
            try:
                sink.close()
            except Exception:
                log.exception("closing %s failed", type(sink).__name__)
