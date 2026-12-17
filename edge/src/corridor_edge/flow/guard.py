"""Limits for live flow recordings (municipal server protection, ADR 0007 and the task brief).

* Live contact only on weekdays between 09:00 and 17:00 Europe/Istanbul; a session never runs
  past 17:00.
* A session is at most `max_session_min` minutes.
* A ledger (`data/raw/edge_telemetry/live_ledger.json`, gitignored) adds up the live minutes of
  every session of one budget (`budget_id`); a new session must fit in what is left.
"""

from __future__ import annotations

import json
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ISTANBUL = ZoneInfo("Europe/Istanbul")
OPENS, CLOSES = time(9, 0), time(17, 0)


def local(now: datetime) -> datetime:
    return now.astimezone(ISTANBUL)


def window_reason(now: datetime) -> str | None:
    """None when live contact is allowed now, otherwise why not."""
    t = local(now)
    if t.weekday() >= 5:
        return f"{t:%A} is a weekend day: live sessions only on weekdays"
    if not OPENS <= t.time() < CLOSES:
        return f"{t:%H:%M} Istanbul time is outside 09:00-17:00"
    return None


def minutes_to_close(now: datetime) -> float:
    t = local(now)
    close = t.replace(hour=CLOSES.hour, minute=0, second=0, microsecond=0)
    return max(0.0, (close - t).total_seconds() / 60)


def next_opening(now: datetime) -> datetime:
    """The next time the window opens (now, if it is open)."""
    t = local(now)
    if window_reason(now) is None:
        return t
    day = t if t.time() < OPENS else t + timedelta(days=1)
    day = day.replace(hour=OPENS.hour, minute=0, second=0, microsecond=0)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


class Ledger:
    def __init__(self, path: Path, budget_id: str, budget_min: float) -> None:
        self.path, self.budget_id, self.budget_min = path, budget_id, budget_min

    def _load(self) -> dict:
        if not self.path.exists():
            return {"budgets": {}}
        return json.loads(self.path.read_text("utf-8"))

    def sessions(self) -> list[dict]:
        return self._load()["budgets"].get(self.budget_id, [])

    def used_min(self) -> float:
        return round(sum(s.get("minutes", 0.0) for s in self.sessions()), 2)

    def left_min(self) -> float:
        return max(0.0, self.budget_min - self.used_min())

    def add(self, entry: dict) -> None:
        data = self._load()
        data["budgets"].setdefault(self.budget_id, []).append(entry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")
        tmp.replace(self.path)


def plan_minutes(
    now: datetime, wanted_min: float, max_session_min: float, ledger: Ledger
) -> tuple[float, str | None]:
    """How long a session may run now: (minutes, refusal reason or None)."""
    if why := window_reason(now):
        return 0.0, why
    if wanted_min <= 0:
        return 0.0, "--minutes must be positive (a live session always has an end)"
    allowed = min(wanted_min, max_session_min, minutes_to_close(now), ledger.left_min())
    if ledger.left_min() <= 0.5:
        return 0.0, (
            f"live budget '{ledger.budget_id}' is used up ({ledger.used_min():.1f} of "
            f"{ledger.budget_min:g} min)"
        )
    if allowed < 1:
        return 0.0, "less than one minute left before 17:00"
    return allowed, None
