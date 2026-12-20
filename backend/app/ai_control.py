"""Runtime commands for the AI bridge and its simulation (DRAFT `ai/control`, ADR 0009).

Admins and operators send them through the REST API. The backend checks them, writes an audit
event, rate-limits them per user and publishes them; the ai-bridge answers in its `ai/status`
(`runtime.last_command`). The commands act on the SIMULATION: a controller switch waits for a
phase boundary and every signal still passes the PhaseMachine and the backend's command gateway.
"""

from __future__ import annotations

import time
import uuid
from collections import defaultdict, deque
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import config
from .auth import User
from .contracts import AiControlChecked as AiControl

SCENARIO = (
    r"^(base|am_peak|pm_peak|incident|live_camera|am_peak_100|pm_peak_100|pm_peak_110|pm_peak_120|"
    r"pm_incident|pm_emergency|event_kordon|offpeak|camera_calibrated_[a-z0-9_]{1,48})$"
)
Command = Literal[
    "set_controller", "set_scenario", "set_speed", "dispatch_emergency", "reset",
    "set_demand", "inject_incident", "clear_incident", "set_shadow",
]  # fmt: skip
Controller = Literal[
    "fixed_time", "webster", "dqn", "ippo",
    "optimised_fixed", "actuated", "max_pressure", "marl_v2",
]  # fmt: skip


class ControlRequest(BaseModel):
    """POST /ai/control. Fields as in the `ai_control` contract, without the audit fields."""

    model_config = ConfigDict(extra="forbid")

    command: Command
    controller: Controller | None = None
    guard: bool | None = None
    gate: bool | None = None
    scenario: str | None = Field(None, pattern=SCENARIO)
    speed: int | None = Field(None, ge=1, le=8)
    route_id: str | None = Field(None, pattern=r"^[a-z0-9_]{1,48}$")
    vehicle_type: Literal["ambulance", "fire_truck"] | None = None
    demand_pct: int | None = Field(None, ge=60, le=130)
    link_id: str | None = Field(None, pattern=r"^[A-Za-z0-9_#:.-]{1,64}$")
    lane: int | None = Field(None, ge=0, le=7)
    duration_s: int | None = Field(None, ge=60, le=3600)
    enabled: bool | None = None

    @model_validator(mode="after")
    def _needed(self) -> ControlRequest:
        need = {
            "set_controller": ["controller"],
            "set_scenario": ["scenario"],
            "set_speed": ["speed"],
            "dispatch_emergency": ["vehicle_type"],
            "set_demand": ["demand_pct"],
            "inject_incident": ["link_id", "lane", "duration_s"],
            "set_shadow": ["enabled"],
        }.get(self.command, [])
        if missing := [f for f in need if getattr(self, f) is None]:
            raise ValueError(f"{self.command} needs {', '.join(missing)}")
        return self


class ControlAccepted(BaseModel):
    command_id: str
    command: Command
    published: bool = Field(description="sent to the broker; the bridge answers in ai_runtime")


class RateLimiter:
    """At most `limit` commands per user in `window_s` seconds."""

    def __init__(self, limit: int, window_s: float = 60.0, clock=time.monotonic) -> None:
        self.limit, self.window_s, self.clock = limit, window_s, clock
        self._seen: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, user: str) -> bool:
        now, q = self.clock(), self._seen[user]
        while q and now - q[0] > self.window_s:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


limiter = RateLimiter(config.AI_CONTROL_PER_MIN)


def payload(req: ControlRequest, user: User) -> dict:
    """The validated `ai_control` payload (raises ValueError)."""
    body = req.model_dump(exclude_none=True)
    if body["command"] == "dispatch_emergency":
        body.setdefault("route_id", "corridor")
    body |= {"command_id": str(uuid.uuid4()), "requested_by": user.username, "role": user.role}
    return AiControl.model_validate(body).model_dump(mode="json", exclude_none=True)
