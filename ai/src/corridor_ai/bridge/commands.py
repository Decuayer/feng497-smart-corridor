"""Turn phase changes in SUMO into v0.2 ``signal_command`` messages."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from corridor_ai.bridge.messages import Light

if TYPE_CHECKING:
    from corridor_ai.sim.core import CorridorSim

Override = Callable[[str], tuple[str, str, str] | None]


class CommandStream:
    """One command per phase change, plus extensions while a green is kept.

    A command asks for ``green_duration_s`` seconds of green. Plans know their green in advance;
    an adaptive policy asks for the minimum green and extends it in steps of 10 s, never beyond
    the maximum green. The first command for a light is its first phase *change*, so that the
    backend's clock for the minimum and maximum green starts with a green it knows.
    """

    EXTEND_BEFORE_S = 2  # send the extension this long before the requested green ends

    def __init__(self, lights: dict[str, Light], tls_ids: list[str], valid_for_ms: int) -> None:
        self.lights = {t: lights[t] for t in tls_ids}
        self.valid_for_ms = valid_for_ms
        self.issuer, self.mode = "webster", "adaptive"
        self.planned: Callable[[str, int], float] | None = None  # (tls, phase) -> green
        self._switches: dict[str, int] = {}
        self._granted: dict[str, float] = {}  # tls -> requested green, only after a first change
        self.restart(None)

    def restart(self, sim: CorridorSim | None) -> None:
        """New session: after a link loss the controllers have moved on by themselves."""
        self.session_id = str(uuid.uuid4())
        self._seq = dict.fromkeys(self.lights, 0)
        self._granted.clear()
        self._was_held: set[str] = set()
        if sim is not None:
            self._switches = {t: sim.machines[t].switches for t in self.lights}

    def collect(
        self, sim: CorridorSim, preempted: dict[str, tuple[int, ...]], override: Override
    ) -> list[dict[str, Any]]:
        """Payloads for the second that was just simulated.

        ``preempted``: light -> phases that serve the emergency vehicle.
        """
        lim = sim.cfg.limits
        held = {t for t, phases in preempted.items() if sim.machines[t].current_green in phases}
        # A plan changes exactly at the end of its green, so it needs no early extension.
        margin = self.EXTEND_BEFORE_S if self.planned is None else -1
        out = []
        for tls in self.lights:
            m = sim.machines[tls]
            changed = m.switches != self._switches.get(tls, 0)
            self._switches[tls] = m.switches
            if changed:
                green = float(lim.min_green_s)
                if self.planned is not None and tls not in preempted:
                    green = min(max(self.planned(tls, m.phase), green), float(lim.max_green_s))
                self._granted[tls] = green
                out.append(self._payload(tls, m.phase, green, override(tls)))
            elif tls in self._granted and not m.in_transition:
                step = float(lim.min_green_s)
                if tls in preempted and tls not in held:
                    continue  # about to change to the emergency phase
                ending = self._granted[tls] - m.green_elapsed <= margin
                newly_held = tls in held and tls not in self._was_held
                if (ending or newly_held) and m.green_elapsed + step <= lim.max_green_s:
                    self._granted[tls] = max(self._granted[tls], m.green_elapsed + step)
                    out.append(self._payload(tls, m.phase, step, override(tls)))
        self._was_held = held
        return out

    def _payload(
        self, tls: str, phase: int, green: float, override: tuple[str, str, str] | None
    ) -> dict[str, Any]:
        light = self.lights[tls]
        self._seq[tls] += 1
        issuer, mode, request_id = self.issuer, self.mode, None
        if override is not None:
            issuer, mode, request_id = override[0] or issuer, override[1], override[2]
        body = {
            "command_id": str(uuid.uuid4()),
            "intersection_id": light.id,
            "session_id": self.session_id,
            "sequence": self._seq[tls],
            "issuer": issuer,
            "mode": mode,
            "target_phase": {
                "phase_id": light.phase_ids[phase],
                "green_duration_s": round(float(green), 1),
            },
            "transition": {"yellow_s": 3, "all_red_s": 1},
            "valid_for_ms": self.valid_for_ms,
        }
        if request_id is not None:
            body["emergency_request_id"] = request_id
        return body
