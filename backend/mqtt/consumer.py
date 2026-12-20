"""MQTT connection of the backend: subscribes, feeds the hub and publishes for it."""

import asyncio
import json
import logging
import ssl

import aiomqtt
from app import config
from app.hub import Hub
from app.messages import build

log = logging.getLogger("consumer")  # "mqtt" is aiomqtt's own logger, set to WARNING


class MqttPublisher:
    """Publishes through the current connection. While disconnected nothing is queued: an old
    signal command must never be sent late."""

    def __init__(self) -> None:
        self.client: aiomqtt.Client | None = None

    async def publish(self, topic: str, msg: dict, qos: int = 1, retain: bool = False) -> bool:
        if self.client is None:
            return False
        try:
            await self.client.publish(
                f"{config.MQTT_TOPIC_PREFIX}/{topic}", json.dumps(msg), qos=qos, retain=retain
            )
            return True
        except aiomqtt.MqttError as exc:
            log.warning("publish to %s failed: %s", topic, exc)
            return False


def _status(status: str, reason: str) -> dict:
    body = {"device_id": "backend", "status": status, "reason": reason}
    return build("device_status", body)


async def _heartbeat(publisher: MqttPublisher) -> None:
    reason = "startup"
    while True:
        await publisher.publish("backend/status", _status("online", reason), retain=True)
        reason = "heartbeat"
        await asyncio.sleep(config.HEARTBEAT_S)


async def run_consumer(hub: Hub, publisher: MqttPublisher) -> None:
    """Reconnects forever; the API stays up even when the broker is down."""
    tls = ssl.create_default_context(cafile=config.MQTT_CA_FILE) if config.MQTT_USE_TLS else None
    while True:
        heartbeat = None
        try:
            async with aiomqtt.Client(
                config.MQTT_HOST,
                config.MQTT_PORT,
                username=config.MQTT_USERNAME,
                password=config.MQTT_PASSWORD,
                tls_context=tls,
                will=aiomqtt.Will(
                    f"{config.MQTT_TOPIC_PREFIX}/backend/status",
                    json.dumps(_status("offline", "last_will")),
                    qos=1,
                    retain=True,
                ),
            ) as client:
                log.info("connected to MQTT %s:%s", config.MQTT_HOST, config.MQTT_PORT)
                for topic, qos in config.SUBSCRIPTIONS:
                    await client.subscribe(f"{config.MQTT_TOPIC_PREFIX}/{topic}", qos=qos)
                await client.subscribe("$SYS/broker/#", qos=0)  # the broker's own counters
                publisher.client = client
                hub.state.mqtt_connected = True
                heartbeat = asyncio.create_task(_heartbeat(publisher))
                try:
                    async for msg in client.messages:
                        if str(msg.topic).startswith("$SYS/"):
                            hub.perf.broker_value(str(msg.topic), msg.payload)
                            continue
                        await hub.handle(str(msg.topic), msg.payload)
                finally:
                    # The broker sends no last will after a clean disconnect, so say goodbye:
                    # the AI and the controllers switch to local control without waiting.
                    await publisher.publish(
                        "backend/status", _status("offline", "shutdown"), retain=True
                    )
        except aiomqtt.MqttError as exc:
            log.warning("MQTT connection lost (%s); retrying in 3s", exc)
        finally:
            publisher.client = None
            hub.state.mqtt_connected = False
            if heartbeat:
                heartbeat.cancel()
        await asyncio.sleep(3)
