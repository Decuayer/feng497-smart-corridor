"""The integration hub: handles every inbound MQTT message and publishes the results.

One handler per topic. Each one parses (strict, see messages.py), updates the state, tells the
dashboards and, where the contract says so, publishes to the AI or the controllers.
"""

import json
import logging
import time
import uuid
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Protocol

from pydantic import ValidationError

from . import config
from .cameras import CameraRejected, CameraStore, Changes, Transition
from .contracts.models import ControllerState, EmergencyRequest, SignalCommand
from .gateway import CommandGateway, CommandRejected
from .logstore import LogStore
from .messages import Message, build, parse
from .normalize import event_from_request
from .perf import Performance
from .registry import LIGHTS
from .state import TrafficState
from .v2i import ActiveTrips, V2iRejected, V2iVerifier, parse_keys
from .ws import WSManager

log = logging.getLogger("hub")


class Publisher(Protocol):
    async def publish(self, topic: str, msg: dict, qos: int = 1, retain: bool = False) -> bool: ...


class NullPublisher:
    """No broker (demo mode, tests): nothing is sent."""

    async def publish(self, topic: str, msg: dict, qos: int = 1, retain: bool = False) -> bool:
        return False


def _in_order(transitions: list[Transition]) -> list[list[Transition]]:
    """Groups of one direction for the log. A camera that changed twice within the same second
    keeps its order, so that its last log entry says what is true now."""
    rounds: list[list[Transition]] = []
    changes: Counter[str] = Counter()
    for t in transitions:
        if changes[t.camera_id] == len(rounds):
            rounds.append([])
        rounds[changes[t.camera_id]].append(t)
        changes[t.camera_id] += 1
    return [
        group
        for r in rounds
        for down in (True, False)
        if (group := [t for t in r if t.down == down])
    ]


class Hub:
    def __init__(
        self,
        state: TrafficState,
        ws: WSManager,
        publisher: Publisher | None = None,
        v2i_keys: dict[str, bytes] | None = None,
        cameras: CameraStore | None = None,
    ) -> None:
        self.state, self.ws = state, ws
        # Live IZUM cameras: a separate store, observability only (never self.state).
        self.cameras = cameras or CameraStore()
        self._camera_transitions: list[Transition] = []  # logged at the next tick
        self.publisher = publisher or NullPublisher()
        self.logs = LogStore()
        self.perf = Performance()
        self.ws.on_sent = self.perf.fanout.add
        self.trips = ActiveTrips()
        self.verifier = V2iVerifier(parse_keys(config.V2I_KEYS) if v2i_keys is None else v2i_keys)
        self.gateway = CommandGateway(self.trips)

    # ---- dispatch ------------------------------------------------------------------------
    async def handle(self, topic: str, payload: bytes) -> None:
        """Never raises for bad input: it is counted, logged and dropped."""
        prefix = config.MQTT_TOPIC_PREFIX.split("/")
        parts = topic.split("/")
        rest = parts[len(prefix) :] if parts[: len(prefix)] == prefix else [None]
        began = time.perf_counter()
        try:
            match rest:
                case ["edge", iid, "queue"]:
                    await self._telemetry(iid, payload)
                case ["edge", "cameras", camera_id, "observation"]:
                    await self._camera_observation(camera_id, payload)
                case ["edge", "cameras", camera_id, "health"]:
                    await self._camera_health(camera_id, payload)
                case ["edge" | "control" as kind, iid, "status"]:
                    await self._device_status(kind, iid, payload)
                case ["ai" | "v2i" as kind, "status"]:
                    await self._device_status(kind, None, payload)
                case ["ai", "metrics"]:
                    await self._sim_metrics(payload)
                case ["ai", "briefing"]:
                    await self._briefing(payload)
                case ["v2i", "emergency", "raw"]:
                    await self._v2i_raw(payload)
                case ["ai", iid, "signal_command"]:
                    await self._signal_command(iid, payload)
                case ["control", iid, "state"]:
                    await self._controller_state(iid, payload)
                case ["logs", component]:
                    await self._log_event(component, payload)
                case _:
                    raise ValueError("unexpected topic")
        except CameraRejected as exc:  # counted by the camera store only, never with the lights
            log.warning("rejected %s: %s", topic, exc)
        except ValueError as exc:  # includes ValidationError, JSONDecodeError, UnicodeDecodeError
            self.state.rejected_count += 1
            log.warning("rejected %s: %s", topic, short_error(exc))
        except Exception:  # one odd message must not stop the consumer
            self.state.rejected_count += 1
            self.perf.errors += 1
            log.exception("failed to handle a message on %s", topic)
        finally:
            # per kind of topic, e.g. edge/queue, ai/signal_command: ids are left out
            kind = "/".join(str(rest[i]) for i in (0, -1)) if rest != [None] else "other"
            self.perf.message(kind, time.perf_counter() - began)

    def _parse(self, payload: bytes, type_: str, iid: str | None) -> Message | None:
        """The message, or None if it arrived before."""
        msg = parse(payload, type_)
        # The topic is what the broker ACL protects, so the payload must agree with it.
        if iid is not None and msg.body.intersection_id != iid:
            raise ValueError("intersection_id in topic and payload differ")
        return None if self.state.is_duplicate(msg.env.message_id) else msg

    # ---- edge ----------------------------------------------------------------------------
    async def _telemetry(self, iid: str, payload: bytes) -> None:
        if msg := self._parse(payload, "queue_telemetry", iid):
            for reading in self.state.ingest(msg):
                await self.ws.broadcast("telemetry", reading)

    async def _device_status(self, kind: str, iid: str | None, payload: bytes) -> None:
        # No duplicate check: the retained status comes again after every reconnect.
        msg = parse(payload, "device_status")
        if msg.body.intersection_id != iid:
            raise ValueError("intersection_id in topic and payload differ")
        status, key = msg.body.status, f"{kind}/{iid}" if iid else kind
        old = self.state.devices.get(key, {})
        before = old.get("status")
        # One correlation id from "offline" to "back online"; None while the device is fine.
        outage = old.get("outage") or (str(uuid.uuid4()) if status == "offline" else None)
        self.state.devices[key] = {
            "device_id": msg.body.device_id,
            "kind": kind,
            "intersection_id": iid,
            "status": status,
            "reason": msg.body.reason,
            "last_seen": time.time(),
            "outage": outage if status == "offline" else None,
        }
        if kind == "ai":
            await self._ai_runtime(msg)
        if kind == "edge":
            (self.state.offline.add if status == "offline" else self.state.offline.discard)(iid)
            await self.ws.broadcast("status", {"intersection_id": iid, "status": status})
        if status == before or (before is None and status != "offline"):
            return
        sensor, data = kind == "edge", {"detector_id": msg.body.device_id}
        if status == "offline":
            await self.emit(
                "sensor_offline" if sensor else "link_lost",
                "warning",
                f"{msg.body.device_id} is offline ({msg.body.reason})",
                iid,
                data,
                outage,
            )
        elif before == "offline":
            await self.emit(
                "sensor_online" if sensor else "link_restored",
                "info",
                f"{msg.body.device_id} is back online",
                iid,
                data,
                outage,
            )

    async def _ai_runtime(self, msg: Message) -> None:
        """The ai-bridge's runtime block: shown, and the answer to a command is audited."""
        rt = msg.body.runtime
        if rt is None:
            return
        new = rt.model_dump(mode="json", exclude_none=True)
        new["status"] = msg.body.status
        old = self.state.ai_runtime or {}
        self.state.ai_runtime = new
        if new != old:
            await self.ws.broadcast("ai_runtime", new)
        cmd, before = new.get("last_command"), old.get("last_command")
        if cmd and cmd != before and cmd["result"] != "pending":
            text = f"ai-bridge {cmd['result']} {cmd['command']}"
            if cmd.get("reason"):
                text += f": {cmd['reason']}"
            severity = "info" if cmd["result"] == "applied" else "warning"
            await self.emit(
                "operator_command", severity, text, data=dict(cmd), correlation_id=cmd["command_id"]
            )

    async def _sim_metrics(self, payload: bytes) -> None:
        """The twin's live measurements (ADR 0011): shown, never used for control."""
        if not (msg := self._parse(payload, "sim_metrics", None)):
            return
        if not msg.env.synthetic or msg.env.sim_time_s is None:
            raise ValueError("sim_metrics must be marked synthetic and carry sim_time_s")
        new = msg.body.model_dump(mode="json")
        new |= {"sim_time_s": msg.env.sim_time_s, "received": time.time()}
        last, trail = self.state.sim_metrics, self.state.sim_trail
        if last and new["sim_time_s"] < last["sim_time_s"]:
            trail.clear()  # a new run
        if not new["link_speeds"] and last and trail:
            new["link_speeds"] = last["link_speeds"]  # sent every 5 s only
        self.state.sim_metrics = new
        net = new["network"]
        point = {
            "sim_time_s": new["sim_time_s"],
            "vehicles": net["vehicles"],
            "waiting_outside": net["waiting_outside"],
            "production_veh_km_h": net["production_veh_km_h"],
            "total_delay_veh_h": net["total_delay_veh_h"],
            "shadow_vehicles": (new["shadow"] or {}).get("vehicles"),
            "shadow_delay_veh_h": (new["shadow"] or {}).get("total_delay_veh_h"),
        }
        trail.append(point)
        await self.ws.broadcast("sim_metrics", new)

    async def control(self, body: dict, user: str) -> bool:
        """Audit and publish an `ai_control` command (already validated)."""
        args = {k: v for k, v in body.items() if k not in ("command_id", "requested_by", "role")}
        await self.emit(
            "operator_command",
            "info",
            f"{user} sent {body['command']} to the AI",
            data=args | {"user": user, "role": body["role"]},
            correlation_id=body["command_id"],
        )
        msg = build("ai_control", body, correlation_id=body["command_id"])
        return await self.publisher.publish("ai/control", msg)

    # ---- emergencies ---------------------------------------------------------------------
    async def _v2i_raw(self, payload: bytes) -> None:
        if not (msg := self._parse(payload, "v2i_emergency_raw", None)):
            return
        try:
            req = self.verifier.verify(msg.body)
        except V2iRejected as exc:
            # key_id is not trusted here, so it is not logged.
            await self.emit(
                "other",
                "warning",
                f"V2I frame rejected: {exc}",
                None,
                {"rejected": True, "channel": msg.body.channel},
                exc.request_id,
            )
            raise
        await self._emergency(req, msg)

    async def _emergency(self, req: EmergencyRequest, cause: Message | None) -> None:
        rid = str(req.request_id)
        known = self.trips.is_active(rid)
        self.trips.update(req)
        out = build(
            "emergency_request",
            req,
            correlation_id=rid,
            sim_time_s=cause.env.sim_time_s if cause else None,
            synthetic=bool(cause and cause.env.synthetic),
        )
        await self.publisher.publish("emergency/request", out)
        ev = event_from_request(parse(json.dumps(out), "emergency_request"))
        self.state.set_emergency(ev)
        await self.ws.broadcast("emergency", ev.model_dump(mode="json"))
        if req.request_type == "cancel":
            await self.emit(
                "other",
                "info",
                f"Emergency trip of {req.vehicle_id} ended",
                None,
                {"vehicle_id": req.vehicle_id, "ended": True},
                rid,
            )
        elif not known:
            route = ev.next_intersections
            await self.emit(
                "emergency_request_received",
                "info",
                f"Verified {req.vehicle_type} request from {req.vehicle_id}",
                route[0] if route else None,
                {
                    "vehicle_id": req.vehicle_id,
                    "priority": req.priority,
                    "route_intersections": route,
                },
                rid,
            )

    async def housekeeping(self) -> None:
        """Once per second: end trips whose vehicle has gone silent, so no green is held for it.
        Also flags silent cameras as stale and sends coalesced camera events."""
        for req in self.trips.expired():
            self.verifier.forget_trip(req.vehicle_id)
            log.warning("no update from %s: ending its emergency trip", req.vehicle_id)
            await self._emergency(req.model_copy(update={"request_type": "cancel"}), None)
        await self._camera_tick(self.cameras.tick())
        self.perf.tick()

    # ---- live IZUM cameras: observability only -------------------------------------------
    # Nothing here touches self.state, the gateway, the trips or control/...: the cameras are
    # shown, never used for control (docs/decisions/0006-live-camera-observability.md).
    async def _camera_observation(self, camera_id: str, payload: bytes) -> None:
        async with self._camera_errors(camera_id):
            msg = self._camera_parse(camera_id, payload, "camera_observation")
            await self._camera_changes(self.cameras.observe(camera_id, msg))

    async def _camera_health(self, camera_id: str, payload: bytes) -> None:
        async with self._camera_errors(camera_id):
            msg = self._camera_parse(camera_id, payload, "camera_health")
            await self._camera_changes(self.cameras.on_health(camera_id, msg))

    @asynccontextmanager
    async def _camera_errors(self, camera_id: str) -> AsyncIterator[None]:
        """An unexpected error is still a camera reject: the intersection counters never move."""
        try:
            yield
        except CameraRejected:
            raise
        except Exception as exc:
            log.exception("failed to handle a camera message")
            raise self.cameras.reject("error", "internal error") from exc

    def _camera_parse(self, camera_id: str, payload: bytes, type_: str) -> Message:
        self.cameras.check_topic(camera_id)
        try:
            return parse(payload, type_)
        except ValueError as exc:
            raise self.cameras.reject("invalid", short_error(exc)) from None

    async def _camera_changes(self, changes: Changes) -> None:
        """A camera message: its events go out at once (rate-limited per camera by the store);
        its up/down transition waits for the next tick, where many become one log event."""
        if changes.camera:
            await self.ws.broadcast("camera", changes.camera)
        if changes.health:
            await self.ws.broadcast("camera_health", changes.health)
        if changes.transition:
            self._camera_transitions.append(changes.transition)
        for s in changes.sightings:
            name = s["class"].replace("_", " ")
            kind = "Synthetic camera" if s["synthetic"] else "Camera"
            await self.emit(
                "other",
                "info",
                f"{kind} {s['camera_id']} saw {s['count']} {name}(s). Observability only: "
                "no preemption, the green corridor needs a verified V2I request.",
                data={"kind": "camera_emergency_vehicle_seen", **s},
            )

    async def _camera_tick(self, ticked: list[Changes]) -> None:
        """Once per second: one `camera_batch` event when several cameras changed (one camera
        keeps the single `camera` / `camera_health` events), then the buffered transitions as
        log events: one per camera, or one per direction when CAMERA_LOG_AGGREGATE or more
        changed at once (a fleet stop or a backend restart must not flood the event log)."""
        cameras = [c.camera for c in ticked if c.camera]
        health = [c.health for c in ticked if c.health]
        if len({*(c["camera_id"] for c in cameras), *(h["camera_id"] for h in health)}) > 1:
            await self.ws.broadcast("camera_batch", {"cameras": cameras, "health": health})
        else:
            for camera in cameras:
                await self.ws.broadcast("camera", camera)
            for event in health:
                await self.ws.broadcast("camera_health", event)
        transitions = self._camera_transitions + [c.transition for c in ticked if c.transition]
        self._camera_transitions = []
        for group in _in_order(transitions):
            if len(group) >= max(1, config.CAMERA_LOG_AGGREGATE):
                await self._camera_log_many(group, group[0].down)
            else:
                for t in group:
                    await self._camera_log(t)

    async def _camera_log(self, t: Transition) -> None:
        kind = "Synthetic camera" if t.synthetic else "Live IZUM camera"
        text = f"is {t.state.lower()}" if t.down else "is back online"
        # No intersection_id: a camera outage takes no data away from any light.
        await self.emit(
            "sensor_offline" if t.down else "sensor_online",
            "warning" if t.down else "info",
            f"{kind} {t.camera_id} {text} (observability only)",
            None,
            {
                "detector_id": f"izum-camera:{t.camera_id}",
                "camera_id": t.camera_id,
                "state": t.state,
                "previous": t.previous,
                "synthetic": t.synthetic,
            },
            t.outage,
        )

    async def _camera_log_many(self, group: list[Transition], down: bool) -> None:
        ids = sorted(t.camera_id for t in group)
        synthetic = all(t.synthetic for t in group)
        kind = "synthetic cameras" if synthetic else "IZUM cameras"
        states = dict(sorted(Counter(t.state for t in group).items()))
        shown = ", ".join(ids[:8]) + (f" and {len(ids) - 8} more" if len(ids) > 8 else "")
        text = "are down" if down else "are back online"
        await self.emit(
            "sensor_offline" if down else "sensor_online",
            "warning" if down else "info",
            f"{len(ids)} {kind} {text}: {shown} (observability only)",
            None,
            {
                "detector_id": "izum-camera:*",
                "camera_ids": ids,
                "count": len(ids),
                "states": states,
                "outages": {t.camera_id: t.outage for t in group},
                "synthetic": synthetic,
                "aggregated": True,
            },
        )

    # ---- signal commands -----------------------------------------------------------------
    async def _signal_command(self, iid: str, payload: bytes) -> None:
        msg = None
        try:
            if not (msg := self._parse(payload, "signal_command", iid)):
                return
            forward = self.gateway.check(msg)
        except ValueError as exc:
            rule = exc.rule if isinstance(exc, CommandRejected) else "schema"
            await self._command_rejected(iid, rule, short_error(exc), msg, payload)
            raise
        cmd: SignalCommand = msg.body
        age = datetime.now(timezone.utc) - msg.env.timestamp
        self.perf.to_backend.add(max(1000 * age.total_seconds(), 0.0))
        decision = "sim_only"
        if forward:
            out = build(
                "signal_command",
                cmd,
                correlation_id=msg.env.correlation_id,
                sim_time_s=msg.env.sim_time_s,
                synthetic=bool(msg.env.synthetic),
            )
            sent = await self.publisher.publish(f"control/{iid}/signal_command", out)
            decision = "forwarded" if sent else "not_delivered"
            if sent:
                self.perf.forwarded(str(cmd.command_id))
        row = self._command_row(msg, decision)
        self.logs.commands.append(row)
        self.state.signals[iid] = {
            **self.state.signals.get(iid, {}),
            "intersection_id": iid,
            "requested_phase": cmd.target_phase.phase_id,
            "command_mode": cmd.mode,
            "issuer": cmd.issuer,
            "correlation_id": str(msg.env.correlation_id),
            "updated": time.time(),
        }
        await self.ws.broadcast("command", row)
        await self.ws.broadcast("signal", self.state.signals[iid])
        severity = "warning" if decision == "not_delivered" else "debug"
        if cmd.mode == "preemption":
            severity = "info" if severity == "debug" else severity
        await self.emit(
            "signal_command_issued",
            severity,
            f"{cmd.target_phase.phase_id} requested by {cmd.issuer} ({decision})",
            iid,
            {k: row[k] for k in ("command_id", "phase_id", "mode", "decision")},
            msg.env.correlation_id,
            msg.env.sim_time_s,
        )

    async def _command_rejected(
        self, iid: str, rule: str, reason: str, msg: Message | None, payload: bytes
    ) -> None:
        corr, sim_time = (msg.env.correlation_id, msg.env.sim_time_s) if msg else (None, None)
        row = self._command_row(msg, "rejected") if msg else {"decision": "rejected"}
        if not msg:
            corr = _uuid_field(payload, "correlation_id")
            row |= {"correlation_id": corr, "ts": datetime.now(timezone.utc).isoformat()}
        if iid in LIGHTS:
            row["intersection_id"] = iid
        row |= {"rule": rule, "reason": reason}
        self.logs.commands.append(row)
        await self.ws.broadcast("command", row)
        await self.emit(
            "signal_command_rejected",
            "warning",
            f"Signal command rejected: {reason}",
            row.get("intersection_id"),
            {"rule": rule, **({"command_id": row["command_id"]} if msg else {})},
            corr,
            sim_time,
        )

    @staticmethod
    def _command_row(msg: Message, decision: str) -> dict[str, Any]:
        cmd: SignalCommand = msg.body
        return {
            "ts": msg.env.timestamp.isoformat(),
            "correlation_id": str(msg.env.correlation_id),
            "command_id": str(cmd.command_id),
            "intersection_id": cmd.intersection_id,
            "phase_id": cmd.target_phase.phase_id,
            "green_duration_s": cmd.target_phase.green_duration_s,
            "mode": cmd.mode,
            "issuer": cmd.issuer,
            "sequence": cmd.sequence,
            "decision": decision,
        }

    async def _controller_state(self, iid: str, payload: bytes) -> None:
        if not (msg := self._parse(payload, "controller_state", iid)):
            return
        cs: ControllerState = msg.body
        old = self.state.signals.get(iid, {}).get("controller") or {}
        new = cs.model_dump(mode="json", exclude_none=True, exclude={"intersection_id"})
        if cs.last_command:
            self.perf.controller_answer(str(cs.last_command.command_id))
        self.state.signals[iid] = {
            **self.state.signals.get(iid, {}),
            "intersection_id": iid,
            "controller": new,
            "updated": time.time(),
        }
        await self.ws.broadcast("signal", self.state.signals[iid])

        corr, sim_time = msg.env.correlation_id, msg.env.sim_time_s

        async def on_change(active: bool, was: bool, event: str, severity: str, text: str) -> None:
            if active and not was:
                await self.emit(event, severity, text, iid, {"mode": cs.mode}, corr, sim_time)

        await on_change(
            bool(cs.interlock_tripped),
            bool(old.get("interlock_tripped")),
            "interlock_triggered",
            "critical",
            "Hardware interlock blocked conflicting greens",
        )
        await on_change(
            cs.mode == "flashing_yellow",
            old.get("mode") == "flashing_yellow",
            "watchdog_fallback",
            "error",
            "Watchdog fallback: controller flashes yellow",
        )
        await on_change(
            cs.mode == "local_webster",
            old.get("mode") == "local_webster",
            "fallback_webster_engaged",
            # At first contact this is the normal start: no command has reached the light yet.
            "warning" if old else "info",
            "Controller runs its local Webster plan" + ("" if old else " until the first command"),
        )
        last, seen = cs.last_command, (old.get("last_command") or {}).get("command_id")
        if last and last.result == "rejected" and str(last.command_id) != seen:
            await self.emit(
                "signal_command_rejected",
                "warning",
                f"Controller rejected the command: {last.reason or 'no reason given'}",
                iid,
                {"rule": "controller", "command_id": str(last.command_id)},
                corr,
                sim_time,
            )

    # ---- logs ----------------------------------------------------------------------------
    async def _log_event(self, component: str, payload: bytes) -> None:
        if component == "backend":
            return  # our own events: already stored by emit()
        if not (msg := self._parse(payload, "system_log_event", None)):
            return
        if msg.body.component != component:
            raise ValueError("component in topic and payload differ")
        await self.ws.broadcast("log", self.logs.add_event(msg))

    async def _briefing(self, payload: bytes) -> None:
        if msg := self._parse(payload, "operator_briefing", None):
            row = {
                "briefing_id": str(msg.env.message_id),
                "ts": msg.env.timestamp.isoformat(),
                **msg.body.model_dump(mode="json", exclude_none=True),
            }
            self.logs.briefings.append(row)
            await self.ws.broadcast("briefing", row)

    async def emit(
        self,
        event_type: str,
        severity: str,
        message: str,
        intersection_id: str | None = None,
        data: dict | None = None,
        correlation_id: str | uuid.UUID | None = None,
        sim_time_s: float | None = None,
    ) -> None:
        """Create a backend log event: store it, show it, publish it on logs/backend."""
        body = {
            "component": "backend",
            "severity": severity,
            "event_type": event_type,
            "message": message[:500],
            "data": data or {},
        }
        if intersection_id:
            body["intersection_id"] = intersection_id
        out = build("system_log_event", body, correlation_id=correlation_id, sim_time_s=sim_time_s)
        await self.ws.broadcast("log", self.logs.add_event(parse(json.dumps(out), out["type"])))
        await self.publisher.publish("logs/backend", out)


def short_error(exc: ValueError) -> str:
    """One line, without echoing the (untrusted) input into the log."""
    if isinstance(exc, ValidationError):
        errors = exc.errors(include_url=False, include_input=False)
        return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in errors[:3])
    return str(exc)


def _uuid_field(payload: bytes, name: str) -> str | None:
    """A UUID from a message that failed validation, so its rejection can still be traced."""
    try:
        return str(uuid.UUID(json.loads(payload)[name]))
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
