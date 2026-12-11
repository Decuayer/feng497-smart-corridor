"""Signal controller of one intersection, as the ESP32 board should behave (DRAFT, owner: Tolga).

No MQTT and no clock in here: every method gets the time, so tests run in an instant.

* ``SignalController`` is the firmware: stages, remote commands, local plan.
* ``Board`` adds what must work even if the firmware fails: the 1000 ms watchdog and the interlock
  between the firmware and the lamps.

Not modelled: the 35 ms reaction time of the interlock. Only the real hardware can show that.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from testbench.contracts import Light

MIN_GREEN_S, MAX_GREEN_S, YELLOW_S, ALL_RED_S = 10.0, 60.0, 3.0, 1.0
# A green is kept this long after the requested time, so that a command that is a little late does
# not send the light to its local plan. Never beyond the maximum green.
GRACE_S = 5.0
WATCHDOG_S = 1.0


@dataclass
class _Request:
    phase: str
    green_s: float
    expires: float


class SignalController:
    """Follows remote commands; without them it runs the plan stored on the board.

    ASSUMPTION: the local plan uses the fixed greens of registry/phase_plans.json. The real local
    mode is adaptive Webster.
    """

    def __init__(self, light: Light, now: float) -> None:
        self.light = light
        self.order = list(light.phases)
        self.mode, self.stage, self.since = "local_webster", "all_red", now
        self.phase = self.order[0]  # the current green, or the next one during a change
        self.interlock_tripped, self.watchdog_ok = False, True
        self.last_command: dict[str, str] | None = None
        self._commanded = False  # the phase comes from a remote command
        self._green_s = 0.0  # requested green
        self._pending: _Request | None = None  # waits for the minimum green
        self._session, self._sequence = "", -1

    # ---- commands --------------------------------------------------------------------------
    def command(self, cmd: dict[str, Any], now: float) -> None:
        """A valid ``signal_command`` payload. The answer is in ``last_command``."""
        reason = self._refuse(cmd)
        self.last_command = {"command_id": cmd["command_id"], "result": "accepted"}
        if reason:
            self.last_command |= {"result": "rejected", "reason": reason}
            return
        self._session, self._sequence = cmd["session_id"], cmd["sequence"]
        phase = cmd["target_phase"]["phase_id"]
        green = float(cmd["target_phase"]["green_duration_s"])
        if self.stage != "green":  # still changing: everything is red before the new phase starts
            self.phase, self._green_s, self._commanded = phase, green, True
        elif phase == self.phase:  # keep the current green
            shown = now - self.since
            kept = self._green_s if self._commanded else 0.0
            self._green_s = min(max(kept, shown + green), MAX_GREEN_S)
            self._commanded, self._pending, self.mode = True, None, "remote"
            self.last_command["result"] = "applied"
        else:
            self._pending = _Request(phase, green, now + cmd["valid_for_ms"] / 1000)

    def _refuse(self, cmd: dict[str, Any]) -> str | None:
        if cmd["intersection_id"] != self.light.id:
            return "command for another intersection"
        if self.mode in ("lockout", "flashing_yellow"):
            return f"controller is in {self.mode}"
        if cmd["target_phase"]["phase_id"] not in self.light.phases:
            return "unknown phase"
        if not MIN_GREEN_S <= cmd["target_phase"]["green_duration_s"] <= MAX_GREEN_S:
            return "green outside 10-60 s"
        if cmd["transition"] != {"yellow_s": 3, "all_red_s": 1}:
            return "yellow must be 3 s and all-red 1 s"
        if cmd["session_id"] == self._session and cmd["sequence"] <= self._sequence:
            return "old or repeated sequence number"
        return None

    def link_lost(self) -> None:
        """Back to the local plan. A change that has started is finished first."""
        self._pending, self._commanded = None, False
        if self.mode == "remote":
            self.mode = "local_webster"

    # ---- time --------------------------------------------------------------------------------
    def tick(self, now: float) -> None:
        shown = now - self.since
        if self.stage == "green":
            self._tick_green(now, shown)
        elif self.stage == "yellow" and shown >= YELLOW_S:
            self._enter("all_red", now)
        elif self.stage == "all_red" and shown >= ALL_RED_S:
            self._enter("green", now)
            self.mode = "remote" if self._commanded else "local_webster"
            if self._commanded and self.last_command["result"] == "accepted":
                self.last_command["result"] = "applied"

    def _tick_green(self, now: float, shown: float) -> None:
        if self._pending and now > self._pending.expires:
            self._pending = None
            self.last_command |= {"result": "expired", "reason": "minimum green not reached"}
        if self._pending:
            if shown >= MIN_GREEN_S:
                p, self._pending = self._pending, None
                self._change(p.phase, now, p.green_s)
            return
        if self._commanded:
            limit = min(self._green_s + GRACE_S, MAX_GREEN_S)
        else:
            plan = self.light.phases[self.phase].default_green_s
            limit = min(max(plan, MIN_GREEN_S), MAX_GREEN_S)
        if shown >= limit:
            following = self.order[(self.order.index(self.phase) + 1) % len(self.order)]
            self._change(following, now, None)

    def _change(self, phase: str, now: float, green_s: float | None) -> None:
        self.phase, self._commanded, self._green_s = phase, green_s is not None, green_s or 0.0
        self._enter("yellow", now)

    def _enter(self, stage: str, now: float) -> None:
        self.stage, self.since = stage, now

    # ---- failures ------------------------------------------------------------------------------
    def flash(self, now: float, mode: str) -> None:
        self.mode, self._pending, self._commanded = mode, None, False
        self._enter("flashing_yellow", now)

    def restart(self, now: float) -> None:
        """Out of flashing yellow: all red, then the first phase of the local plan."""
        self.mode, self.phase = "local_webster", self.order[0]
        self._enter("all_red", now)


class Board:
    """Firmware + watchdog + interlock. ``lamps`` is what the road users see."""

    def __init__(self, light: Light, now: float, real: float) -> None:
        self.light = light
        self.firmware = SignalController(light, now)
        self.hung = False  # fault: the firmware does not run any more
        self.stuck: set[str] = set()  # fault: lanes whose green relay does not open
        self._kick = real

    def step(self, now: float, real: float) -> None:
        """``now`` may run faster than real time (simulation); the watchdog uses ``real``."""
        fw = self.firmware
        if not self.hung:
            self._kick = real
            if not fw.watchdog_ok:
                fw.watchdog_ok = True
                if fw.mode != "lockout":
                    fw.restart(now)
            fw.tick(now)
        elif real - self._kick >= WATCHDOG_S and fw.watchdog_ok:
            fw.watchdog_ok = False
            if fw.mode != "lockout":
                fw.flash(now, "flashing_yellow")
        green = sorted(self._relays())
        if not fw.interlock_tripped and any(
            self.light.conflict(a, b) for i, a in enumerate(green) for b in green[i + 1 :]
        ):
            fw.interlock_tripped = True
            fw.flash(now, "lockout")  # stays until somebody has repaired and reset the board

    def _relays(self) -> set[str]:
        """Lanes whose green relay is closed."""
        fw = self.firmware
        wanted = self.light.phases[fw.phase].lanes if fw.stage == "green" else frozenset()
        return set(wanted) | self.stuck

    def lamps(self) -> dict[str, str]:
        fw = self.firmware
        lanes = {ln for p in self.light.phases.values() for ln in p.lanes}
        if fw.stage == "flashing_yellow":  # the interlock also cuts the power of the greens
            return dict.fromkeys(lanes, "flashing_yellow")
        green = self._relays()
        return {ln: "green" if ln in green else "not_green" for ln in lanes}

    def state(self, now: float) -> dict[str, Any]:
        """``controller_state`` payload."""
        fw = self.firmware
        out: dict[str, Any] = {
            "intersection_id": self.light.id,
            "mode": fw.mode,
            "stage": fw.stage,
            "stage_elapsed_s": round(max(now - fw.since, 0.0), 1),
            "interlock_tripped": fw.interlock_tripped,
            "watchdog_ok": fw.watchdog_ok,
        }
        if fw.stage != "flashing_yellow":
            out["phase_id"] = fw.phase
        if fw.last_command:
            out["last_command"] = dict(fw.last_command)
        return out
