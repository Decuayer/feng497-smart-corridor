"""Safety checks for signal commands: the only way from ai/... to control/...

The generated model already enforces the fixed limits (green 10-60 s, yellow 3 s, all-red 1 s).
A command names one phase of the light's phase plan, and a phase never holds conflicting greens,
so conflicting greens cannot be requested. The gateway adds the rules that need context. The
hardware interlock and watchdog stay authoritative.
"""

import time
from dataclasses import dataclass
from datetime import datetime, timezone

from . import config
from .contracts.models import SignalCommand
from .messages import Message
from .registry import LIGHTS
from .v2i import ActiveTrips

MIN_GREEN_S = 10.0
MAX_GREEN_S = 60.0
TRANSITION_S = 4.0  # yellow 3 s + all-red 1 s
TOLERANCE_S = 0.5  # network jitter when the timing is measured on arrival


class CommandRejected(ValueError):
    def __init__(self, rule: str, reason: str) -> None:
        super().__init__(reason)
        self.rule = rule


@dataclass
class _Light:
    session: str
    sequence: int
    phase_id: str
    green_start: float  # on `clock`
    clock: str  # "sim" or "real"


class CommandGateway:
    def __init__(self, trips: ActiveTrips) -> None:
        self.trips = trips
        self._lights: dict[str, _Light] = {}
        self._old_sessions: dict[str, set[str]] = {}

    def check(self, msg: Message) -> bool:
        """Accept the command or raise CommandRejected. True = forward to the controller."""
        cmd: SignalCommand = msg.body
        iid = cmd.intersection_id
        light, last = LIGHTS[iid], self._lights.get(iid)
        session = str(cmd.session_id)

        age = abs((datetime.now(timezone.utc) - msg.env.timestamp).total_seconds())
        if age > config.COMMAND_MAX_AGE_S:
            raise CommandRejected("freshness", f"command is {age:.0f} s old")
        if session in self._old_sessions.get(iid, ()):
            raise CommandRejected("session", "command from a session that was replaced")
        if last and session == last.session and cmd.sequence <= last.sequence:
            raise CommandRejected(
                "sequence", f"sequence {cmd.sequence} after {last.sequence}: out of order"
            )
        phase = cmd.target_phase.phase_id
        if phase not in {p["phase_id"] for p in light["phases"]}:
            raise CommandRejected("phase_plan", f"{iid} has no phase {phase}")
        self._check_emergency(msg, cmd)
        green_start, clock = self._check_timing(msg, cmd, last)

        if last and session != last.session:
            self._old_sessions.setdefault(iid, set()).add(last.session)
        self._lights[iid] = _Light(session, cmd.sequence, phase, green_start, clock)
        return light["actuation"] == "hil"

    def _check_emergency(self, msg: Message, cmd: SignalCommand) -> None:
        if cmd.mode not in ("preemption", "recovery"):
            if cmd.issuer == "emergency_preemption":
                raise CommandRejected("emergency", f"issuer {cmd.issuer} with mode {cmd.mode}")
            return
        rid = str(cmd.emergency_request_id) if cmd.emergency_request_id else None
        if rid is None:
            raise CommandRejected("emergency", f"mode {cmd.mode} without emergency_request_id")
        if str(msg.env.correlation_id) != rid:
            raise CommandRejected("emergency", "correlation_id differs from emergency_request_id")
        known = self.trips.is_active(rid) if cmd.mode == "preemption" else self.trips.is_known(rid)
        if not known:
            raise CommandRejected("emergency", "no verified emergency request with this id")

    @staticmethod
    def _check_timing(msg: Message, cmd: SignalCommand, last: _Light | None) -> tuple[float, str]:
        """Minimum green since the last change, and maximum green for extensions.

        Simulations may run faster than real time, so their commands are timed with sim_time_s.
        """
        sim = msg.env.sim_time_s is not None
        if last and str(cmd.session_id) == last.session and sim != (last.clock == "sim"):
            raise CommandRejected("session", "a session cannot switch between sim and real time")
        now, clock = (msg.env.sim_time_s, "sim") if sim else (time.monotonic(), "real")
        tolerance = 0.0 if sim else TOLERANCE_S
        fresh = last is None or last.clock != clock
        if sim and not fresh and str(cmd.session_id) != last.session:
            fresh = True  # a new simulation run starts its own clock
        if fresh:
            return now + TRANSITION_S, clock
        if cmd.target_phase.phase_id == last.phase_id:  # extension of the current green
            total = max(now - last.green_start, 0.0) + cmd.target_phase.green_duration_s
            if total > MAX_GREEN_S + tolerance:
                raise CommandRejected(
                    "max_green", f"green would last {total:.0f} s (max {MAX_GREEN_S:.0f} s)"
                )
            return last.green_start, clock
        shown = now - last.green_start
        if shown < MIN_GREEN_S - tolerance:
            raise CommandRejected(
                "min_green", f"{last.phase_id} green for {max(shown, 0):.0f} s (min 10 s)"
            )
        return now + TRANSITION_S, clock
