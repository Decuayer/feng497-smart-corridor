"""Unattended live sessions: wait for each slot, run it, write down what happened.

Replaces the shell loop that lost the peaks of 2026-12-21 (it skipped a slot when the Mac was on
battery at its first minute, and it died with the terminal session). Rules:

* A slot on battery is not skipped: power is checked again every `poll_s` until too little of the
  slot is left.
* A run that ends early without a server guard (sleep, crash) is started again in the same slot,
  at the earliest `retry_after_s` later.
* A server guard or HTTP 403/429 (exit code 3) cancels every remaining slot: only a person
  decides to connect again. A flag file keeps that decision for later schedules as well.
* `status.json` always says what the scheduler is doing and how each slot ended.

The limits themselves (weekdays 09:00-17:00, session length, budget, one connection) stay in the
commands this module starts; it adds none and weakens none.
"""

from __future__ import annotations

import json
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml

from .guard import ISTANBUL

MIN_USEFUL_S = 120
GUARD_EXIT = 3  # exit code of the live commands after a guard stop


@dataclass(frozen=True)
class Slot:
    name: str
    start: datetime
    end: datetime
    command: list[str]  # arguments of `python -m corridor_edge`; {minutes} is filled in

    @classmethod
    def parse(cls, raw: dict) -> Slot:
        day = str(raw["date"])

        def at(clock: str) -> datetime:
            return datetime.strptime(f"{day} {clock}", "%Y-%m-%d %H:%M").replace(tzinfo=ISTANBUL)

        slot = cls(raw["name"], at(raw["start"]), at(raw["end"]), [str(a) for a in raw["command"]])
        if slot.end <= slot.start:
            raise ValueError(f"{slot.name}: the end is not after the start")
        return slot


def load_plan(path: Path) -> list[Slot]:
    slots = [Slot.parse(s) for s in yaml.safe_load(path.read_text("utf-8"))["slots"]]
    slots.sort(key=lambda s: s.start)
    for a, b in zip(slots, slots[1:], strict=False):
        if b.start < a.end:
            raise ValueError(f"{a.name} and {b.name} overlap: one connection at a time")
    return slots


def on_mains() -> bool:
    """False only when `pmset` says battery; machines without `pmset` count as mains."""
    try:
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return True
    return "Battery Power" not in out.stdout


class Scheduler:
    def __init__(
        self,
        slots: list[Slot],
        run: Callable[[list[str]], int],
        status_path: Path,
        stop_flag: Path,
        *,
        power: Callable[[], bool] = on_mains,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
        poll_s: float = 20,
        retry_after_s: float = 90,
    ) -> None:
        self.slots, self.run_command = slots, run
        self.status_path, self.stop_flag = status_path, stop_flag
        self.power, self.clock, self.sleep = power, clock, sleep
        self.poll_s, self.retry_after_s = poll_s, retry_after_s
        self.results: dict[str, dict] = {
            s.name: {
                "state": "planned",
                "start": s.start.isoformat(),
                "end": s.end.isoformat(),
                "runs": [],
            }
            for s in slots
        }

    def _stamp(self) -> str:
        return datetime.fromtimestamp(self.clock(), ISTANBUL).isoformat(timespec="seconds")

    def _status(self, doing: str) -> None:
        data = {"updated_at": self._stamp(), "doing": doing, "slots": self.results}
        self.status_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.status_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")
        tmp.replace(self.status_path)

    def _say(self, slot: Slot, state: str) -> None:
        if self.results[slot.name]["state"] != state:
            print(f"{self._stamp()} {slot.name}: {state}", flush=True)
        self.results[slot.name]["state"] = state
        self._status(f"{slot.name}: {state}")

    def run(self) -> int:
        """0 = every slot was handled, GUARD_EXIT = stopped by a guard."""
        for slot in self.slots:
            if self.stop_flag.exists():
                self._say(slot, "cancelled: an earlier session was stopped by a guard")
                continue
            self._slot(slot)
        guard = self.stop_flag.exists()
        self._status("stopped by a guard" if guard else "finished")
        return GUARD_EXIT if guard else 0

    def _slot(self, slot: Slot) -> None:
        start, end = slot.start.timestamp(), slot.end.timestamp()
        while self.clock() < start:
            self._say(slot, "waiting for the start")
            self.sleep(max(0.05, min(self.poll_s, start - self.clock())))
        runs = self.results[slot.name]["runs"]
        waited_for_power = False
        while end - self.clock() >= MIN_USEFUL_S:
            if not self.power():
                waited_for_power = True
                self._say(slot, "waiting for mains power (no connection on battery)")
                self.sleep(self.poll_s)
                continue
            minutes = int((end - self.clock()) // 60)
            self._say(slot, "running")
            begin = self._stamp()
            code = self.run_command([a.format(minutes=minutes) for a in slot.command])
            runs.append({"from": begin, "to": self._stamp(), "exit_code": code})
            if code == 0:
                return self._say(slot, "done")
            if code == GUARD_EXIT:
                self.stop_flag.parent.mkdir(parents=True, exist_ok=True)
                self.stop_flag.write_text(f"{self._stamp()} {slot.name}\n", "utf-8")
                return self._say(slot, "stopped by a server guard")
            self._say(slot, f"ended with exit code {code}, trying again")
            self.sleep(self.retry_after_s)
        if runs:
            return self._say(slot, "ended early, slot over")
        why = "no mains power during the slot" if waited_for_power else "its time had passed"
        self._say(slot, f"missed: {why}")
