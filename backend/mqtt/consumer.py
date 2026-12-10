"""MQTT consumer: contract topics in, backend state + WebSocket broadcasts out."""

import asyncio
import logging
import ssl

import aiomqtt
from app import config
from app.messages import Message, parse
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
            # The schema only allows auth.verified = true.
            msg = parse(payload, "emergency_request")
            if state.is_duplicate(msg.env.message_id):
                return
            ev = event_from_request(msg)
            state.set_emergency(ev)
            await ws.broadcast("emergency", ev.model_dump(mode="json"))
        elif len(rest) == 3 and rest[0] == "edge" and rest[2] == "queue":
            msg = parse(payload, "queue_telemetry")
            _check_topic(msg, rest[1])
            if state.is_duplicate(msg.env.message_id):
                return
            for reading in state.ingest(msg):
                await ws.broadcast("telemetry", reading)
        elif len(rest) == 3 and rest[0] == "edge" and rest[2] == "status":
            # No duplicate check: the retained status comes again after every reconnect.
            msg = parse(payload, "device_status")
            _check_topic(msg, rest[1])
            iid, status = rest[1], msg.body.status
            if status == "offline":
                state.offline.add(iid)
            else:
                state.offline.discard(iid)
            await ws.broadcast("status", {"intersection_id": iid, "status": status})
    except ValueError as exc:  # includes ValidationError, JSONDecodeError and UnicodeDecodeError
        state.rejected_count += 1
        log.warning("rejected %s: %s", topic, _short(exc))


def _check_topic(msg: Message, iid: str) -> None:
    """The topic is what the ACL protects, so the payload must agree with it."""
    if msg.body.intersection_id != iid:
        raise ValueError("intersection_id in topic and payload differ")


def _short(exc: ValueError) -> str:
    """One line per error, without echoing the (untrusted) input into the log."""
    if isinstance(exc, ValidationError):
        errors = exc.errors(include_url=False, include_input=False)
        return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in errors[:3])
    return str(exc)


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
                state.mqtt_connected = True
                async for msg in client.messages:
                    await handle_message(str(msg.topic), msg.payload, state, ws)
        except aiomqtt.MqttError as exc:
            log.warning("MQTT connection lost (%s); retrying in 3s", exc)
            state.mqtt_connected = False
            await asyncio.sleep(3)
