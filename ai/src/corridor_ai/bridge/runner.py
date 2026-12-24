"""The live loop: SUMO second by second, signal control, and the messages around it.

``Bridge`` has no MQTT code. It gets the verified requests and the link state as arguments and
returns messages, so it is tested without a broker. ``__main__`` adds the connections.
"""

from __future__ import annotations

import logging
import time
from collections import namedtuple
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from corridor_ai.bridge.actions import SimActions, ev_types_file
from corridor_ai.bridge.commands import CommandStream
from corridor_ai.bridge.live_metrics import LiveMetrics
from corridor_ai.bridge.messages import Light, load_lights, log_event_payload, request_to_v01
from corridor_ai.bridge.policy import MarlController, PolicyError
from corridor_ai.bridge.shadow import TAKEOVER, Shadow
from corridor_ai.bridge.world import Transponders, camera_payload
from corridor_ai.common.config import ExperimentConfig
from corridor_ai.common.log_events import build_log_event
from corridor_ai.common.registry import Fixture, active_twin, controlled_lights
from corridor_ai.congestion.evaluate import (
    b1_plans,
    named_routes,
    portfolio,
    sumo_net,
)
from corridor_ai.congestion.strategies import NEEDS_PLANS, StrategySpec, build_controllers
from corridor_ai.control.fixed_time import fixed_time_controller
from corridor_ai.control.topology import load_topology
from corridor_ai.control.webster import OnlineWebster
from corridor_ai.decision_support.synthetic_logs import QueueMonitor, SyntheticLogConfig
from corridor_ai.emergency.intake import VTYPE_TO_VEHICLE_TYPE
from corridor_ai.emergency.preemption import PreemptionManager
from corridor_ai.emergency.scenario import ev_departures
from corridor_ai.sim.core import CorridorSim

log = logging.getLogger("bridge")
_Detector = namedtuple("_Detector", "detector_id intersection_id approach edge lanes")
# The backend logs these itself when it verifies a request.
BACKEND_EVENTS = {"emergency_request_received"}
LEARNED = ("dqn", "ippo", "marl_v2")
# Contract name -> strategy of the study (congestion/strategies.py). Webster is the online variant
# of control/webster.py, also the fallback without a link.
STRATEGY = {"fixed_time": "b0", "optimised_fixed": "b1", "actuated": "b2"}
CONTROLLERS = ("webster", *STRATEGY, "max_pressure", *LEARNED)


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


def live_overrides(control_mode: str = "network") -> dict[str, Any]:
    """Settings of the live simulation on top of the config files. Recordings for the dashboard use
    the same, so that they show what the live demo does."""
    return {
        **{f"sim.{k}": v for k, v in portfolio()["sim"].items()},
        "env.control_mode": control_mode,
        "emergency.preempt_lights": "network",
        "sim.write_tripinfo": False,
    }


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
            from corridor_ai.marl.evaluate import checkpoint_algo

            name = "dqn" if checkpoint_algo(Path(policy)) == "dqn" else "ippo"
            self.checkpoints[name], policy = policy, name
        self.active = policy  # one of CONTROLLERS
        self._extras = (False, False)
        self._changing: set[str] = set()  # lights that finish a change before a new controller
        self.pending: str | None = None  # requested, waits for a phase boundary
        self.notice: str | None = None
        self._learned: dict[str, MarlController] = {}
        self.switched: str | None = None  # controller that took over in the last step
        self.guard = self.gate = False  # spillback guard (S4), perimeter gating (S5)
        self.lights = load_lights()
        self.agent_tls = controlled_lights(fixture, cfg.env.control_mode)
        missing = [t for t in fixture.agents.values() if t not in self.lights]
        if missing:
            raise ValueError(
                f"fixture {fixture.name} has pilots that are not in the registry: {missing[:3]}; "
                "use a fixture of izmir_twin_v2 or v3"
            )
        self.pilots = [x for x in self.lights.values() if x.pilot]
        self.transponders = Transponders(v2i_keys or {}, self.lights)
        # Lights without a registry id are controlled in the simulation only: no signal_command.
        named = [t for t in self.agent_tls.values() if t in self.lights]
        self.commands = CommandStream(self.lights, named, valid_for_ms=15_000)
        self._todo: list[tuple[str, dict[str, Any]]] = []  # operator actions, next second
        self.demand_pct = 100
        self._takeover = False  # another controller since the last second
        self.shadow_on = False
        self.shadow: Shadow | None = None
        self.metrics: LiveMetrics | None = None
        self.sim: CorridorSim | None = None
        self.link_up = True
        self.policy_failed = False
        self._inserted = 0  # emergency vehicles added on demand

    # ---- life cycle ----------------------------------------------------------------------
    def start(self, seed: int) -> None:
        """Start SUMO and run the warm-up (fixed-time). Emergency vehicles come afterwards."""
        cfg = self.cfg
        end_s = cfg.sim.warmup_s + cfg.sim.horizon_s
        files = [Path(p) for p in self.fixture.demand.get("extra_files", [])]
        if self.fixture.corridor_routes:  # types and routes; the vehicles come on demand
            files.append(ev_types_file(self.fixture, cfg))
        if self.shadow_on:  # its warm-up runs at the same time
            self.shadow = Shadow(self.fixture, cfg, seed, files, self.demand_pct)
        sim = CorridorSim(self.fixture, cfg, seed=seed, extra_route_files=files)
        sim.start()
        self.sim = sim
        self.actions = SimActions(sim)
        self._todo = []
        if self.demand_pct != 100:
            self.actions.do_demand(self.demand_pct)
        self.topology = load_topology(str(self.fixture.net))
        self._learned.clear()  # policies keep references to the models of one run
        tls_ids = list(self.agent_tls.values())
        self.background = fixed_time_controller(
            sim.models, cfg.limits, [t for t in sim.models if t not in set(tls_ids)]
        )
        self.webster = OnlineWebster(sim.models, cfg.limits, tls_ids)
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
        warmup = fixed_time_controller(sim.models, cfg.limits)
        # detectors need only the last minutes of the warm-up
        early = max(cfg.sim.warmup_s - 300, 0)
        sim.run_controllers([warmup], early)
        sim.second_hooks += [self.webster.count, self.queues]
        sim.run_controllers([warmup], cfg.sim.warmup_s - early)
        net, study = sumo_net(str(self.fixture.net)), portfolio()
        routes = {}
        if self._twin_scenario():
            for name, edges in named_routes(net, self.fixture).items():
                routes[name] = {"label": study["routes"][name]["label"], "edges": edges}
        self.metrics = LiveMetrics(
            sim, net, self.topology, set(self.fixture.agents.values()),
            {t: x.id for t, x in self.lights.items()}, routes,
            study["mfd"]["critical_vehicles"] if routes else None,
        )  # fmt: skip
        self.metrics.actions = self.actions
        sim.second_hooks += [self.manager.update, self.metrics]
        self._departures = ev_departures(cfg, seed, end_s) if self.fixture.corridor_edges else []
        if self.shadow:
            self.shadow.wait_ready()
        self.commands.restart(sim)
        self._select()

    def close(self) -> dict[str, float]:
        if self.shadow:
            self.shadow.close()
            self.shadow = None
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
            policy = MarlController(path, self.cfg, self.sim.models, self.agent_tls, self.topology)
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

    def request_controller(
        self, name: str, guard: bool = False, gate: bool = False
    ) -> tuple[str, str | None]:
        """Ask for another controller. It takes over in the next second, each light at its own
        phase boundary; the PhaseMachine keeps every limit anyway. A learned controller
        without a usable checkpoint is refused and Webster runs instead.
        Returns (result, reason): "pending", "applied" or "rejected"."""
        if name not in CONTROLLERS:
            return "rejected", f"unknown controller {name}"
        if name in LEARNED and self._load(name) is None:
            self.pending = "webster" if self.active != "webster" else None
            self._extras = (False, False)
            self._event("warning", "fallback_webster_engaged", self.notice or "Webster")
            return "rejected", self.notice
        self.notice = None
        if gate and not portfolio().get("gate"):
            return "rejected", "perimeter gating has no configuration"
        same = (name, guard, gate) == (self.active, self.guard, self.gate)
        if same and self.pending is None:
            return "applied", None
        self.pending, self._extras = name, (guard, gate)
        return "pending", None

    def _switch_if_safe(self) -> str | None:
        """Apply a pending switch. A light in yellow or all-red finishes that change first and
        takes the new controller at its own phase boundary: with 38 lights there is hardly ever
        a second in which none is changing. Returns the new controller or None."""
        if self.pending is None:
            return None
        self._changing = {t for t, m in self.sim.machines.items() if m.in_transition}
        old, self.active, self.pending = self.active, self.pending, None
        self.guard, self.gate = self._extras
        self.policy_failed = False
        self._event("info", "other", f"Controller switched from {old} to {self.active}.")
        self._select()
        return self.active

    def _select(self) -> None:
        """Choose the controller and describe its commands."""
        c, sim = self.commands, self.sim
        if self.fallback or self.active == "webster":
            parts = [self.webster, self.background]
            c.issuer = "webster"
            c.mode = "fallback_webster" if self.fallback else "adaptive"
            c.planned = self.webster.planned_green
            if not self.fallback and (self.guard or self.gate):
                parts, c.planned = self._strategy("webster", self.webster), None
        else:
            parts = self._strategy(self.active, self.policy)
            c.planned = None
            c.issuer = self.policy.issuer if self.policy else self.active
            c.mode = (
                "fixed_time" if self.active in ("fixed_time", "optimised_fixed") else "adaptive"
            )
        for p in parts:
            p.reset(sim)
        self.controllers = parts
        self._takeover = True

    def _twin_scenario(self) -> str:
        """Scenario of the congestion study's twin that is running, "" on other networks."""
        twin = active_twin() + "_"
        return self.fixture.name.removeprefix(twin) if self.fixture.name.startswith(twin) else ""

    def _strategy(self, name: str, policy=None) -> list:
        """Controllers of a strategy of the study, as in the evaluation."""
        study = portfolio()
        base = study["live"]["max_pressure"] if name == "max_pressure" else STRATEGY.get(name, name)
        spec = StrategySpec(base, self.cfg.env.control_mode, self.guard, self.gate)
        plans = None
        if base in NEEDS_PLANS:
            plans = b1_plans(self._twin_scenario(), self.sim.models, self.cfg.limits)
        return build_controllers(
            spec, self.fixture, self.cfg, self.sim.models, self.topology, study, plans, policy
        )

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

    def add_emergency(
        self, kind: str = "ambulance", request_id: str | None = None, route: str | None = None
    ) -> str | None:
        """Put an emergency vehicle on a corridor route now. Returns its SUMO id.

        With ``request_id`` it stands in for a vehicle with its own transponder (a verified request
        from outside), otherwise it gets one of the simulated transponders. It drives the fixture's
        KPI route unless ``route`` names another one, at SUMO's speed, so its position can differ
        from the reported one.
        """
        route = route or self.fixture.kpi_route
        if route not in self.fixture.corridor_routes:
            return None
        self._inserted += 1
        vehicle = f"demand{self._inserted}"
        if request_id is not None:
            self.transponders.external[request_id] = vehicle
        self.act("emergency", vehicle=vehicle, kind=kind, route=route)
        return vehicle

    # ---- operator actions on the traffic -------------------------------------------------
    def act(self, name: str, **kw: Any) -> None:
        """Change the traffic before the next second, here and in the shadow baseline."""
        self._todo.append((name, kw))

    def set_demand(self, pct: int) -> None:
        self.demand_pct = pct
        self.act("demand", pct=pct)

    def inject_incident(self, link_id: str, lane: int, duration_s: int) -> str:
        """Raises ValueError for a lane that does not exist. Returns the street."""
        street = self.actions.check_incident(link_id, lane)
        self._inserted += 1
        self.act("incident", vehicle=f"incident{self._inserted}", link_id=link_id, lane=lane,
                 duration_s=duration_s)  # fmt: skip
        self._event("warning", "other", f"Incident injected on {street} (simulation): lane "
                    f"{lane + 1} blocked for {duration_s} s.")  # fmt: skip
        return street

    def clear_incident(self) -> bool:
        if self.actions.incident is None:
            return False
        self.act("clear_incident")
        return True

    # ---- one second ----------------------------------------------------------------------
    def step(self) -> Outbox:
        sim, out = self.sim, Outbox()
        self.switched = self._switch_if_safe()
        while self._departures and self._departures[0][0] <= sim.time_s:
            self.add_emergency(VTYPE_TO_VEHICLE_TYPE[self._departures.pop(0)[1]])
        todo, self._todo = self._todo, []
        takeover, self._takeover = self._takeover, False
        if takeover:  # the totals belong to one strategy, here and in the shadow baseline
            self.metrics.totals.takeover(sim)
        if self.shadow:
            self._shadow("begin_step", [(TAKEOVER, {})] * takeover + todo)
        for name, kw in todo:
            self.actions.apply(name, kw)
        began = time.perf_counter()
        try:
            requests = self._decide(sim)
        except PolicyError as exc:
            log.error("%s", exc)
            self.policy_failed = True
            self._event("error", "anomaly_detected", f"Learned policy disabled: {exc}")
            self._event("warning", "fallback_webster_engaged", "Local adaptive Webster control.")
            self._select()
            requests = self._decide(sim)
        requests = {**requests, **self.manager.requests(sim)}
        decided = time.perf_counter() - began
        sim.step_second(requests)
        self.actions.after_step()
        self.metrics.timed(sim.sumo_wall_s, decided)
        if self.shadow:
            self._shadow("end_step")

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

    def _decide(self, sim) -> dict[str, int | None]:
        requests: dict[str, int | None] = {}
        for c in self.controllers:
            requests.update(c.act(sim))
        self._changing = {t for t in self._changing if sim.machines[t].in_transition}
        return {t: k for t, k in requests.items() if t not in self._changing}

    def _shadow(self, call: str, *args: Any) -> None:
        """The shadow is an extra for the dashboard: when it fails, the live run goes on."""
        try:
            getattr(self.shadow, call)(*args)
        except (OSError, EOFError, RuntimeError) as exc:
            log.error("shadow baseline stopped: %s", exc)
            self.shadow.close()
            self.shadow, self.shadow_on = None, False
            self.notice = "The shadow baseline stopped; the live simulation goes on."

    def metrics_payload(self) -> dict[str, Any]:
        """The `sim_metrics` payload of this moment."""
        return self.metrics.payload(self.sim, self.shadow.latest if self.shadow else None)
