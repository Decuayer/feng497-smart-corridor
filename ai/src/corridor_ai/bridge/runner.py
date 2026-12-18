"""The live loop: SUMO second by second, signal control, and the messages around it.

``Bridge`` has no MQTT code. It gets the verified requests and the link state as arguments and
returns messages, so it is tested without a broker. ``__main__`` adds the connections.
"""

from __future__ import annotations

import logging
from collections import namedtuple
from dataclasses import dataclass, field
from typing import Any

from corridor_ai.bridge.commands import CommandStream
from corridor_ai.bridge.messages import Light, load_lights, log_event_payload, request_to_v01
from corridor_ai.bridge.policy import MarlController, PolicyError
from corridor_ai.bridge.world import Transponders, camera_payload, insert_vehicle
from corridor_ai.common.config import ExperimentConfig
from corridor_ai.common.log_events import build_log_event
from corridor_ai.common.registry import Fixture, controlled_lights
from corridor_ai.control.fixed_time import fixed_time_controller
from corridor_ai.control.webster import OnlineWebster
from corridor_ai.decision_support.synthetic_logs import QueueMonitor, SyntheticLogConfig
from corridor_ai.emergency.preemption import PreemptionManager
from corridor_ai.emergency.scenario import write_ev_routes
from corridor_ai.sim.core import CorridorSim

log = logging.getLogger("bridge")
_Detector = namedtuple("_Detector", "detector_id intersection_id approach edge lanes")
# The backend logs these itself when it verifies a request.
BACKEND_EVENTS = {"emergency_request_received"}
CONTROLLERS = ("fixed_time", "webster", "dqn", "ippo")
LEARNED = ("dqn", "ippo")


@dataclass
class Outbox:
    """Messages of one simulated second, as payloads."""

    commands: list[dict[str, Any]] = field(default_factory=list)
    telemetry: list[dict[str, Any]] = field(default_factory=list)
    frames: list[tuple[str, dict[str, Any]]] = field(default_factory=list)  # (request id, payload)
    events: list[tuple[str | None, dict[str, Any]]] = field(default_factory=list)  # (corr. id, ..)


def queue_detectors(lights: list[Light]) -> list[_Detector]:
    """One detector per approach of the pilots. An approach is one SUMO edge."""
    out = []
    for light in lights:
        edges: dict[str, list[str]] = {}
        for ln in light.lanes:
            edges.setdefault(ln.approach, []).append(ln.sumo_lane.rsplit("_", 1)[0])
        for approach, e in edges.items():
            name = approach.replace("_", "-")
            out.append(_Detector(f"{light.id}:{approach}", light.id, name, e[0], len(e)))
    return out


class Bridge:
    def __init__(
        self,
        fixture: Fixture,
        cfg: ExperimentConfig,
        policy: str = "webster",
        v2i_keys: dict[str, bytes] | None = None,
        checkpoints: dict[str, str] | None = None,
    ) -> None:
        """``policy``: "webster", "fixed_time", "dqn", "ippo" (needs ``checkpoints``) or a
        checkpoint path (as before). ``checkpoints``: {"dqn": path, "ippo": path}."""
        self.fixture, self.cfg = fixture, cfg
        self.checkpoints = dict(checkpoints or {})
        self._strict = policy not in CONTROLLERS  # an explicit checkpoint must load
        if policy not in CONTROLLERS:  # a checkpoint path: its algorithm names the controller
            from pathlib import Path

            from corridor_ai.marl.evaluate import checkpoint_algo

            name = "dqn" if checkpoint_algo(Path(policy)) == "dqn" else "ippo"
            self.checkpoints[name], policy = policy, name
        self.active = policy  # fixed_time | webster | dqn | ippo
        self.pending: str | None = None  # requested, waits for a phase boundary
        self.notice: str | None = None
        self._learned: dict[str, MarlController] = {}
        self.switched: str | None = None  # controller that took over in the last step
        self.lights = load_lights()
        self.agent_tls = controlled_lights(fixture, cfg.env.control_mode)
        missing = [t for t in self.agent_tls.values() if t not in self.lights]
        if missing:
            raise ValueError(
                f"fixture {fixture.name} has lights that are not in the registry: {missing[:3]}; "
                "use an osm_alsancak_v1 fixture"
            )
        self.pilots = [x for x in self.lights.values() if x.pilot]
        self.transponders = Transponders(v2i_keys or {}, self.lights)
        tls_ids = list(self.agent_tls.values())
        self.commands = CommandStream(self.lights, tls_ids, valid_for_ms=15_000)
        self.sim: CorridorSim | None = None
        self.link_up = True
        self.policy_failed = False
        self._inserted = 0  # emergency vehicles added on demand

    # ---- life cycle ----------------------------------------------------------------------
    def start(self, seed: int) -> None:
        """Start SUMO and run the warm-up (fixed-time). Emergency vehicles come afterwards."""
        cfg = self.cfg
        end_s = cfg.sim.warmup_s + cfg.sim.horizon_s
        extra = []
        if self.fixture.corridor_edges:  # also without scheduled vehicles: they may come on demand
            extra.append(write_ev_routes(self.fixture, cfg, seed, end_s))
        sim = CorridorSim(self.fixture, cfg, seed=seed, extra_route_files=extra)
        sim.start()
        self.sim = sim
        tls_ids = list(self.agent_tls.values())
        self.background = fixed_time_controller(
            sim.models, cfg.limits, [t for t in sim.models if t not in set(tls_ids)]
        )
        self.webster = OnlineWebster(sim.models, cfg.limits, tls_ids)
        self.fixed = fixed_time_controller(sim.models, cfg.limits, tls_ids)
        if self.active in LEARNED:
            self._load(self.active, strict=self._strict)
            if self.active not in self._learned:
                self.active = "webster"
        self.manager = PreemptionManager(self.fixture, cfg, enabled=True, auto_intake=False)
        self.queues = QueueMonitor(queue_detectors(self.pilots), SyntheticLogConfig(), [])
        self._seen_events = {id(self.manager): 0, id(self.queues): 0}
        self._requests: set[str] = set()  # request ids given to the manager
        self._own_events: list[dict[str, Any]] = []
        self.transponders.reset()
        sim.second_hooks += [self.webster.count, self.queues]
        warmup = fixed_time_controller(sim.models, cfg.limits)
        sim.run_controllers([warmup], cfg.sim.warmup_s)
        sim.second_hooks.append(self.manager.update)
        self.commands.restart(sim)
        self._select()

    def close(self) -> dict[str, float]:
        return self.sim.close() if self.sim is not None and self.sim.started else {}

    # ---- control mode --------------------------------------------------------------------
    @property
    def policy(self) -> MarlController | None:
        """The learned policy in use (None for fixed-time and Webster)."""
        return self._learned.get(self.active)

    @property
    def fallback(self) -> bool:
        return not self.link_up or self.policy_failed

    def _load(self, name: str, strict: bool = False) -> MarlController | None:
        """The learned controller `name`, loaded once. strict: errors raise (start-up with an
        explicit checkpoint); otherwise None and a notice."""
        if name in self._learned:
            return self._learned[name]
        path = self.checkpoints.get(name)
        try:
            if not path:
                raise ValueError(f"no {name.upper()} checkpoint configured")
            policy = MarlController(path, self.cfg, self.sim.models, self.agent_tls)
        except (ImportError, OSError, ValueError, RuntimeError, KeyError) as exc:
            if strict:
                raise
            self.notice = f"{name.upper()} not available ({str(exc)[:120]}): Webster instead"
            log.warning("%s", self.notice)
            return None
        if policy.fixture != self.fixture.name:
            log.warning("policy was trained on %s, not %s", policy.fixture, self.fixture.name)
        self._learned[name] = policy
        return policy

    def request_controller(self, name: str) -> tuple[str, str | None]:
        """Ask for another controller. It takes over at the next phase boundary (no light in
        yellow or all-red); the PhaseMachine keeps every limit anyway. A learned controller
        without a usable checkpoint is refused and Webster runs instead.
        Returns (result, reason): "pending", "applied" or "rejected"."""
        if name not in CONTROLLERS:
            return "rejected", f"unknown controller {name}"
        if name in LEARNED and self._load(name) is None:
            self.pending = "webster" if self.active != "webster" else None
            self._event("warning", "fallback_webster_engaged", self.notice or "Webster")
            return "rejected", self.notice
        self.notice = None
        if name == self.active and self.pending is None:
            return "applied", None
        self.pending = name
        return "pending", None

    def _switch_if_safe(self) -> str | None:
        """Apply a pending switch at a phase boundary. Returns the new controller or None."""
        if self.pending is None:
            return None
        if any(self.sim.machines[t].in_transition for t in self.agent_tls.values()):
            return None
        old, self.active, self.pending = self.active, self.pending, None
        self.policy_failed = False
        self._event("info", "other", f"Controller switched from {old} to {self.active}.")
        self._select()
        return self.active

    def _select(self) -> None:
        """Choose the controller and describe its commands."""
        c = self.commands
        if self.policy is not None and not self.fallback:
            self.controller = self.policy
            c.issuer, c.mode, c.planned = self.policy.issuer, "adaptive", None
        elif self.active == "fixed_time" and not self.fallback:
            self.controller = self.fixed
            c.issuer, c.mode, c.planned = "fixed_time", "fixed_time", None
        else:
            self.controller = self.webster
            c.issuer = "webster"
            c.mode = "fallback_webster" if self.fallback else "adaptive"
            c.planned = self.webster.planned_green

    def _event(self, severity: str, event_type: str, message: str) -> None:
        self._own_events.append(
            build_log_event("ai", severity, event_type, message, self.sim.time_s)
        )

    def set_link(self, up: bool) -> None:
        """Link to the backend lost or restored. While it is down every light runs Webster, no
        command is sent, and no emergency green is held: there are no verified updates."""
        if up == self.link_up:
            return
        self.link_up = up
        if up:
            self._event("info", "link_restored", "Backend link restored; commands are sent again.")
            self.commands.restart(self.sim)
        else:
            self._event("warning", "link_lost", "Backend link lost.")
            self._event("warning", "fallback_webster_engaged", "Local adaptive Webster control.")
            self.manager.release_all(self.sim.time_s, "link_lost")
            self._requests.clear()
        self._select()

    # ---- emergencies ---------------------------------------------------------------------
    def emergency(self, msg: dict[str, Any]) -> None:
        """A verified emergency_request from the backend."""
        rid = msg["payload"]["request_id"]
        cancel = msg["payload"]["request_type"] == "cancel"
        if cancel != (rid in self._requests):
            return  # an update of a known trip, or the end of an unknown one
        vehicle = self.transponders.sumo_vehicle(rid)
        if cancel and vehicle:
            self.manager.pending_messages.pop(vehicle, None)  # it may still wait to enter SUMO
        if vehicle is None and not cancel:
            vehicle = self.add_emergency(msg["payload"]["vehicle_type"], rid)
        if vehicle is None and not cancel:
            self._requests.add(rid)  # report once
            self._event("warning", "other", "Emergency request, but there is no corridor route.")
            return
        self.manager.submit_message(request_to_v01(msg, vehicle or "gone"), self.sim)
        (self._requests.discard if cancel else self._requests.add)(rid)

    def add_emergency(self, kind: str = "ambulance", request_id: str | None = None) -> str | None:
        """Put an emergency vehicle on the corridor route now. Returns its SUMO id.

        With ``request_id`` it stands in for a vehicle with its own transponder (a verified request
        from outside), otherwise it gets one of the simulated transponders. It always drives the
        fixture's KPI route at SUMO's speed, so its position can differ from the reported one.
        """
        if not self.fixture.corridor_edges:
            return None
        self._inserted += 1
        vehicle = f"demand{self._inserted}"
        if request_id is not None:
            self.transponders.external[request_id] = vehicle
        insert_vehicle(self.sim, vehicle, kind)
        return vehicle

    # ---- one second ----------------------------------------------------------------------
    def step(self) -> Outbox:
        sim, out = self.sim, Outbox()
        self.switched = self._switch_if_safe()
        try:
            requests = self.controller.act(sim)
        except PolicyError as exc:
            log.error("%s", exc)
            self.policy_failed = True
            self._event("error", "anomaly_detected", f"Learned policy disabled: {exc}")
            self._event("warning", "fallback_webster_engaged", "Local adaptive Webster control.")
            self._select()
            requests = self.controller.act(sim)
        requests = {**self.background.act(sim), **requests, **self.manager.requests(sim)}
        sim.step_second(requests)

        commands = self.commands.collect(
            sim,
            {t: a.movement.phases for t, a in self.manager.active.items()},
            self.manager.command_mode,
        )
        if self.link_up:
            out.commands = commands
        out.telemetry = [camera_payload(sim, x) for x in self.pilots]
        out.frames = self.transponders.collect(sim)
        for src in (self.manager, self.queues):
            new = src.events[self._seen_events[id(src)] :]
            self._seen_events[id(src)] += len(new)
            self._own_events += [e for e in new if e["event_type"] not in BACKEND_EVENTS]
        out.events = [
            (e.get("correlation_id"), log_event_payload(e, self.lights)) for e in self._own_events
        ]
        self._own_events.clear()
        return out
