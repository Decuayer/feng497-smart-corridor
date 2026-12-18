"""MQTT connections of the bridge and the state of the link to the backend."""

from __future__ import annotations

import json
import logging
import os
import queue
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt

from corridor_ai.bridge.messages import build

log = logging.getLogger("bridge.link")
HEARTBEAT_S = 10.0


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=value lines. Values may contain ';' and ':' (V2I_KEYS), so a shell cannot source it."""
    out = {}
    for line in path.read_text("utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.lstrip().startswith("#"):
            out[key.strip()] = value.strip()
    return out


@dataclass(frozen=True)
class MqttSettings:
    host: str = "localhost"
    port: int = 1883
    prefix: str = "izmir/corridor/v1"
    ca_file: str | None = None
    use_tls: bool = False

    @classmethod
    def from_env(cls, env: dict[str, str]) -> MqttSettings:
        return cls(
            host=env.get("MQTT_HOST") or "localhost",
            port=int(env.get("MQTT_PORT") or 1883),
            prefix=(env.get("MQTT_TOPIC_PREFIX") or cls.prefix).strip("/"),
            ca_file=env.get("MQTT_CA_FILE") or None,
            use_tls=(env.get("MQTT_USE_TLS") or "").lower() in ("1", "true", "yes"),
        )


class Client:
    """One broker connection = one account and one last will.

    Nothing is queued while disconnected, except log events (``keep=True``): an old signal command
    must never arrive late.
    """

    def __init__(
        self,
        settings: MqttSettings,
        account: str,
        password: str,
        status_topic: str | None = None,
        status_payload: Callable[[str, str], dict[str, Any]] | None = None,
        subscriptions: tuple[str, ...] = (),
    ) -> None:
        self.settings, self.status_topic = settings, status_topic
        self._status_payload = status_payload
        self.subscriptions = subscriptions
        self.inbox: queue.SimpleQueue[tuple[str, bytes]] = queue.SimpleQueue()
        self.connected = False
        self.hold = False  # the backend is away: keep log events, it could not store them
        self._kept: deque[tuple[str, str]] = deque(maxlen=500)
        self._last_beat = 0.0
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.username_pw_set(account, password)
        self.client.reconnect_delay_set(1, 5)
        if settings.use_tls:
            self.client.tls_set(ca_certs=settings.ca_file)
        if status_topic:
            self.client.will_set(
                f"{settings.prefix}/{status_topic}",
                json.dumps(self._status("offline", "last_will")),
                qos=1,
                retain=True,
            )
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = lambda _c, _u, m: self.inbox.put((m.topic, m.payload))

    def _status(self, status: str, reason: str) -> dict[str, Any]:
        assert self._status_payload is not None
        return build("device_status", self._status_payload(status, reason))

    def _on_connect(self, client, _userdata, _flags, reason, _props) -> None:
        if reason.is_failure:
            log.error("broker refused the connection: %s", reason)
            return
        for topic in self.subscriptions:
            client.subscribe(f"{self.settings.prefix}/{topic}", qos=1)
        self.connected = True
        self._last_beat = 0.0

    def _on_disconnect(self, *_args) -> None:
        self.connected = False

    def start(self) -> None:
        self.client.connect_async(self.settings.host, self.settings.port, keepalive=15)
        self.client.loop_start()

    def stop(self) -> None:
        if self.status_topic and self.connected:
            self.send(self.status_topic, self._status("offline", "shutdown"), retain=True)
            time.sleep(0.2)
        self.client.disconnect()
        self.client.loop_stop()

    def send(
        self, topic: str, msg: dict[str, Any], qos: int = 1, retain: bool = False, keep=False
    ) -> bool:
        text = json.dumps(msg)
        if keep and (self.hold or not self.connected):
            self._kept.append((topic, text))
            return False
        if not self.connected:
            return False
        if keep:
            self._flush()  # older events first
        self.client.publish(f"{self.settings.prefix}/{topic}", text, qos=qos, retain=retain)
        return True

    def _flush(self) -> None:
        while self._kept and not self.hold:
            topic, text = self._kept.popleft()
            self.client.publish(f"{self.settings.prefix}/{topic}", text, qos=1)

    def publish_status(self) -> None:
        """Send the status now (e.g. the answer to a command), not only with the heartbeat."""
        if self.status_topic and self.connected:
            self.send(self.status_topic, self._status("online", "heartbeat"), retain=True)

    def tick(self) -> None:
        """Call about once per second: heartbeat, and the log events that were kept."""
        if not self.connected:
            return
        self._flush()
        now = time.monotonic()
        if self.status_topic and now - self._last_beat >= HEARTBEAT_S:
            reason = "heartbeat" if self._last_beat else "startup"
            self._last_beat = now
            self.send(self.status_topic, self._status("online", reason), retain=True)

    def messages(self) -> list[tuple[str, bytes]]:
        """Received messages as (topic without prefix, payload)."""
        out = []
        while True:
            try:
                topic, payload = self.inbox.get_nowait()
            except queue.Empty:
                return out
            out.append((topic.removeprefix(self.settings.prefix + "/"), payload))


class LinkMonitor:
    """Is the backend reachable? Broker connected and a fresh `online` backend heartbeat."""

    STALE_S = 25.0  # two missed heartbeats
    GRACE_S = 2.0  # shorter interruptions are ignored

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.up = False
        self._last_online: float | None = None
        self._down_since: float | None = None

    def backend_status(self, status: str) -> None:
        self._last_online = None if status == "offline" else self.clock()

    def update(self, connected: bool) -> bool | None:
        """True / False when the link just came up / went down, else None."""
        now = self.clock()
        fresh = self._last_online is not None and now - self._last_online < self.STALE_S
        if connected and fresh:
            self._down_since = None
            if not self.up:
                self.up = True
                return True
            return None
        if self.up:
            if self._down_since is None:
                self._down_since = now
            if now - self._down_since >= self.GRACE_S:
                self.up, self._down_since = False, None
                return False
        return None


def environment(env_file: Path | None) -> dict[str, str]:
    """Environment variables, with the file's values for those that are not set."""
    return {**(read_env_file(env_file) if env_file else {}), **os.environ}
