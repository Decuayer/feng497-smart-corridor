"""One MQTT connection = one account and, for a device, one last will."""

from __future__ import annotations

import json
import os
import queue
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt


def file_values(env_file: Path) -> dict[str, str]:
    """The settings of a .env file."""
    values = {}
    for line in env_file.read_text("utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.lstrip().startswith("#"):
            values[key.strip()] = value.strip()
    return values


def environment(env_file: Path | None = None) -> dict[str, str]:
    """Environment variables, with the file's values for those that are not set."""
    return {**(file_values(env_file) if env_file else {}), **os.environ}


class Link:
    def __init__(
        self,
        env: dict[str, str],
        account: str,
        will: tuple[str, dict[str, Any]] | None = None,
        subscriptions: tuple[str, ...] = (),
    ) -> None:
        password = env.get(f"MQTT_{account.upper()}_PASSWORD")
        if not password:
            raise SystemExit(
                f"MQTT_{account.upper()}_PASSWORD is not set. Run `python scripts/init_env.py` "
                "and pass --env-file .env"
            )
        self.address = (env.get("MQTT_HOST") or "localhost", int(env.get("MQTT_PORT") or 1883))
        self.prefix = (env.get("MQTT_TOPIC_PREFIX") or "izmir/corridor/v1").strip("/")
        self.subscriptions = subscriptions
        self.inbox: queue.SimpleQueue[tuple[str, bytes]] = queue.SimpleQueue()
        self.connected = False
        self.connections = 0  # a device announces itself again after every reconnect
        c = self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        c.username_pw_set(account, password)
        c.reconnect_delay_set(1, 5)
        if (env.get("MQTT_USE_TLS") or "").lower() == "true":
            c.tls_set(ca_certs=env.get("MQTT_CA_FILE") or None)
        if will:
            c.will_set(f"{self.prefix}/{will[0]}", json.dumps(will[1]), qos=1, retain=True)
        c.on_connect, c.on_disconnect = self._on_connect, self._on_disconnect
        c.on_message = lambda _c, _u, m: self.inbox.put((m.topic, m.payload))

    def _on_connect(self, client, _userdata, _flags, reason, _props) -> None:
        if reason.is_failure:
            print(f"broker refused the connection: {reason}", flush=True)
            return
        for topic in self.subscriptions:
            client.subscribe(f"{self.prefix}/{topic}", qos=1)
        self.connected = True
        self.connections += 1

    def _on_disconnect(self, *_args) -> None:
        self.connected = False

    def start(self) -> Link:
        self.client.connect_async(*self.address, keepalive=15)
        self.client.loop_start()
        return self

    def stop(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()

    def send(self, topic: str, msg: dict[str, Any], retain: bool = False) -> mqtt.MQTTMessageInfo:
        return self.client.publish(f"{self.prefix}/{topic}", json.dumps(msg), qos=1, retain=retain)

    def messages(self) -> list[tuple[str, bytes]]:
        """Received messages as (topic without prefix, payload)."""
        out = []
        while not self.inbox.empty():
            topic, payload = self.inbox.get_nowait()
            out.append((topic[len(self.prefix) + 1 :], payload))
        return out
