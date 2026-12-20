"""Runtime commands for the live bridge (DRAFT ``ai/control``, ADR 0009).

``Runtime`` keeps what the operator chose (controller, scenario, speed) and turns one
``ai_control`` payload into an action on the :class:`Bridge`. It has no MQTT code: ``__main__``
feeds it the verified messages and publishes :meth:`Runtime.payload` in ``ai/status``.
Every command acts on the simulation only; signals still pass the PhaseMachine.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from corridor_ai.common.registry import load_fixture

log = logging.getLogger("bridge")

# Scenario name of the contract -> fixture of ai/configs/fixtures.yaml.
# Every scenario of izmir_twin_v2 (ADR 0010); the first four names are the old ones of the v1 twin.
SCENARIO_FIXTURES = {
    "base": "izmir_twin_v2_offpeak",
    "am_peak": "izmir_twin_v2_am_peak_100",
    "pm_peak": "izmir_twin_v2_pm_peak_100",
    "incident": "izmir_twin_v2_pm_incident",
    # live_camera: the off-peak demand plus the live twin's extra vehicles on the camera's lanes
    # (bridge/live_demand.py, ADR 0008); without recent camera bins it stays on the profile.
    "live_camera": "izmir_twin_v2_offpeak",
    **{
        s: f"izmir_twin_v2_{s}"
        for s in ("am_peak_100", "pm_peak_100", "pm_peak_110", "pm_peak_120", "pm_incident",
                  "pm_emergency", "event_kordon", "offpeak")
    },
}  # fmt: skip
OLD_NAMES = ("base", "am_peak", "pm_peak", "incident", "live_camera")


def scenario_fixture(name: str) -> str:
    if name in SCENARIO_FIXTURES:
        return SCENARIO_FIXTURES[name]
    if re.fullmatch(r"camera_calibrated_[a-z0-9_]{1,48}", name):
        return f"izmir_twin_v2_{name}"
    raise ValueError(f"unknown scenario {name}")


def fixture_scenario(fixture: str) -> str:
    """Contract scenario name for a fixture (others are reported as base)."""
    for scen, fx in SCENARIO_FIXTURES.items():
        if fx == fixture and scen not in OLD_NAMES:
            return scen
    m = re.fullmatch(r"izmir_twin_v2_(camera_calibrated_[a-z0-9_]{1,48})", fixture)
    return m.group(1) if m else "base"


def demand_source(scenario: str, fixture: str) -> str:
    if scenario == "live_camera":
        return "live_camera"
    if scenario.startswith("camera_calibrated_"):
        return "recorded_camera"
    return "izum_profile" if fixture.startswith("izmir_twin") else "synthetic"


@dataclass
class Runtime:
    fixture: str
    speed: float = 1.0
    scenario: str = ""
    restart: bool = False  # the run loop restarts SUMO (scenario change or reset)
    last_command: dict[str, Any] | None = None
    _pending_switch: str | None = field(default=None, repr=False)  # command id

    def __post_init__(self) -> None:
        self.scenario = self.scenario or fixture_scenario(self.fixture)

    # ---- commands --------------------------------------------------------------------------
    def apply(self, bridge, body: dict[str, Any]) -> dict[str, Any]:
        """One validated ai_control payload. Returns last_command for the status."""
        cmd, cid = body["command"], body["command_id"]
        result, reason = "applied", None
        try:
            if cmd == "set_controller":
                result, reason = bridge.request_controller(
                    body["controller"], body.get("guard", False), body.get("gate", False)
                )
                self._pending_switch = cid if result == "pending" else None
            elif cmd == "set_speed":
                self.speed = float(body["speed"])
            elif cmd == "set_scenario":
                fx = scenario_fixture(body["scenario"])
                load_fixture(fx)  # raises for an unknown fixture
                self.fixture, self.scenario, self.restart = fx, body["scenario"], True
            elif cmd == "reset":
                self.restart = True
            elif cmd == "dispatch_emergency":
                route = body.get("route_id", "corridor")
                route = None if route == "corridor" else route  # the KPI route
                if bridge.add_emergency(body["vehicle_type"], route=route) is None:
                    result, reason = "rejected", f"unknown route {route or 'corridor'}"
                else:
                    reason = "operator-dispatched (simulation); preemption via its V2I frames"
            elif cmd == "set_demand":
                bridge.set_demand(int(body["demand_pct"]))
                reason = "for vehicles that enter from now on"
            elif cmd == "inject_incident":
                street = bridge.inject_incident(body["link_id"], body["lane"], body["duration_s"])
                reason = f"{street}, lane {body['lane'] + 1}; clears by itself"
            elif cmd == "clear_incident":
                if not bridge.clear_incident():
                    result, reason = "rejected", "no incident was injected"
            elif cmd == "set_shadow":
                bridge.shadow_on = body["enabled"]
                self.restart = True  # both runs must start together
                reason = "the simulation starts again, so that both runs see the same traffic"
            else:
                result, reason = "rejected", f"unknown command {cmd}"
        except (KeyError, ValueError) as exc:
            result, reason = "rejected", str(exc)[:200]
        log.info("ai/control %s by %s: %s %s", cmd, body.get("requested_by"), result, reason or "")
        self.last_command = {"command_id": cid, "command": cmd, "result": result}
        if reason:
            self.last_command["reason"] = reason[:200]
        return self.last_command

    def switched(self, controller: str) -> None:
        """The bridge applied a pending controller switch at a phase boundary."""
        if self._pending_switch and self.last_command:
            if self.last_command["command_id"] == self._pending_switch:
                self.last_command = {**self.last_command, "result": "applied"}
                self.last_command.pop("reason", None)
        self._pending_switch = None
        log.info("controller now %s", controller)

    # ---- status ----------------------------------------------------------------------------
    def payload(self, bridge, sim_time_s: float | None = None) -> dict[str, Any]:
        """The DRAFT device_status.runtime block."""
        out: dict[str, Any] = {
            "controller": bridge.active,
            "scenario": self.scenario,
            "fixture": self.fixture,
            "demand_source": demand_source(self.scenario, self.fixture),
            "speed": min(self.speed, 8.0),  # the contract's range; --speed may be higher
        }
        for key, value in (("guard", "guard"), ("gate", "gate"), ("demand_pct", "demand_pct"),
                           ("shadow", "shadow_on")):  # fmt: skip
            out[key] = getattr(bridge, value)
        if bridge.pending:
            out["controller_pending"] = bridge.pending
        notice = bridge.notice or ("link lost: local Webster" if bridge.fallback else None)
        if notice:
            out["notice"] = notice[:200]
        if sim_time_s is not None:
            out["sim_time_s"] = round(float(sim_time_s), 1)
        if self.last_command:
            out["last_command"] = self.last_command
        return out
