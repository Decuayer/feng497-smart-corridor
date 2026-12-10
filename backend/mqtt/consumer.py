"""MQTT consumer: contract topics in, backend state + WebSocket broadcasts out."""

import asyncio
import json
import logging
import ssl

import aiomqtt
from app import config
from app.models import EmergencyRequest, QueueTelemetry
from app.normalize import event_from_request
from app.state import TrafficState
from app.ws import WSManager
from pydantic import ValidationError

log = logging.getLogger("consumer")  # "mqtt" is aiomqtt's own logger, set to WARNING


async def handle_message(topic: str, payload: bytes, state: TrafficState, ws: WSManager) -> None:
    prefix = config.MQTT_TOPIC_PREFIX.split("/")
    parts = topic.split("/")
    rest = parts[len(prefix) :] if parts[: len(prefix)] == prefix else None
    try:
        if rest is None:
            raise ValueError("topic outside the configured prefix")
        if rest == ["emergency", "request"]:
            req = EmergencyRequest.model_validate(json.loads(payload))
            # mqtt_topics.md: only requests with auth.verified=true are valid downstream.
            if not req.auth.verified:
                raise ValueError("emergency request not verified")
            ev = event_from_request(req)
            state.set_emergency(ev)
            await ws.broadcast("emergency", ev.model_dump(mode="json"))
        elif len(rest) == 3 and rest[0] == "edge" and rest[2] == "queue":
            msg = QueueTelemetry.model_validate(json.loads(payload))
            # Topic is the source of truth for routing; payload must agree.
            if msg.intersection_id != rest[1]:
                raise ValueError("intersection_id in topic and payload differ")
            for reading in state.ingest(msg):
                await ws.broadcast("telemetry", reading)
        elif len(rest) == 3 and rest[0] == "edge" and rest[2] == "status":
            # ASSUMPTION: heartbeat payload is TBD in the contract; we accept plain
            # "online" / "offline" (Last Will) until Nihat defines it.
            iid, text = rest[1], payload.decode().strip().lower()
            if text == "offline":
                state.offline.add(iid)
            else:
                state.offline.discard(iid)
            await ws.broadcast("status", {"intersection_id": iid, "status": text})
    except (
        ValidationError,
        ValueError,
        UnicodeDecodeError,
    ) as exc:  # JSONDecodeError is a ValueError
        state.rejected_count += 1
        log.warning("rejected %s: %s", topic, exc)


async def run_consumer(state: TrafficState, ws: WSManager) -> None:
    """Reconnects forever; the API stays up even when the broker is down."""
    tls = ssl.create_default_context(cafile=config.MQTT_CA_FILE) if config.MQTT_USE_TLS else None
    while True:
        try:
            async with aiomqtt.Client(
                config.MQTT_HOST,
                config.MQTT_PORT,
                username=config.MQTT_USERNAME,
                password=config.MQTT_PASSWORD,
                tls_context=tls,
            ) as client:
                log.info("connected to MQTT %s:%s", config.MQTT_HOST, config.MQTT_PORT)
                await client.subscribe(config.QUEUE_TOPIC, qos=0)
                await client.subscribe(config.EMERGENCY_TOPIC, qos=1)  # must not be lost
                await client.subscribe(config.STATUS_TOPIC, qos=1)
                async for msg in client.messages:
                    await handle_message(str(msg.topic), msg.payload, state, ws)
        except aiomqtt.MqttError as exc:
            log.warning("MQTT connection lost (%s); retrying in 3s", exc)
            await asyncio.sleep(3)
