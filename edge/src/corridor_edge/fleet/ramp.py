"""Ramp test: how many concurrent connections does the camera server tolerate?

Only by hand (`python -m corridor_edge probe ramp --live`), never automatically. Level 1 = one
stream; after `clean_minutes` without a server-side drop the next level adds one stream on
another known-good camera. The first server-side drop that is not a normal session rotation,
any HTTP 403/429, the kill switch or Ctrl+C stops everything at once. Never above `ceiling`
(hard limit 3). Recommendation: the highest clean level minus one (at least 1).
Result: reports/probe/ramp_<date>.md (+ .json, read by the fleet's budget check).
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from corridor_edge.ingest.config import LiveSettings, Source
from corridor_edge.ingest.supervisor import Supervisor
from corridor_edge.timing import cancel_and_wait

from .killswitch import KillSwitch
from .sources import HARD_CEILING

log = logging.getLogger("corridor_edge.ramp")


@dataclass
class Level:
    level: int
    cameras: list[str]
    seconds: float = 0.0
    clean: bool = False
    rotations: int = 0
    counted_drops: int = 0
    stop_reason: str | None = None


@dataclass
class RampState:
    """The decisions of the ramp test, without any network (tested on its own)."""

    ceiling: int
    clean_s: float
    levels: list[Level] = field(default_factory=list)
    stopped: str | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.ceiling <= HARD_CEILING:
            raise ValueError(f"ceiling must be 1..{HARD_CEILING}")

    @property
    def level(self) -> int:
        return len(self.levels)

    def start(self, cameras: list[str]) -> Level:
        if self.done:
            raise RuntimeError("the ramp test is over")
        lvl = Level(self.level + 1, cameras)
        if len(cameras) != lvl.level:
            raise ValueError("level n needs n cameras")
        self.levels.append(lvl)
        return lvl

    def finish(self, seconds: float, stop_reason: str | None) -> None:
        """The current level ended after `seconds`; `stop_reason` = it was stopped early."""
        lvl = self.levels[-1]
        lvl.seconds = round(seconds, 1)
        lvl.stop_reason = stop_reason
        lvl.clean = stop_reason is None and seconds >= self.clean_s
        if not lvl.clean:
            self.stopped = stop_reason or "level ended early"

    @property
    def done(self) -> bool:
        return self.stopped is not None or self.level >= self.ceiling

    @property
    def highest_clean(self) -> int:
        return max((lvl.level for lvl in self.levels if lvl.clean), default=0)

    @property
    def recommended(self) -> int:
        """Highest clean level minus one, at least 1 (decided by Demir, 2026-12-14)."""
        return max(1, self.highest_clean - 1)


def pick_cameras(candidates: list[Source], n: int) -> list[Source]:
    if len(candidates) < n:
        raise ValueError(f"the ramp test needs {n} known-good cameras, found {len(candidates)}")
    return candidates[:n]


async def run_level(
    sources: list[Source],
    settings: LiveSettings,
    seconds: float,
    kill: KillSwitch | None,
    drop_log: Path | None,
    stop: asyncio.Event,
) -> tuple[float, str | None, int, int]:
    """Keep `sources` streaming for `seconds`. Returns (seconds, stop reason or None,
    rotations, counted drops)."""
    level = len(sources)
    gate = settings.gate.model_copy(
        update={"max_connections": level, "stop_cameras": 1, "stop_same_camera": 1}
    )
    s = settings.model_copy(update={"gate": gate})
    supervisor = Supervisor(sources, s, drop_log=drop_log)
    tally = {"rotations": 0, "counted": 0}
    original = supervisor.log_drop

    def log_drop(camera, failure, wait_s, counted=True, note=None):
        tally["counted" if counted else "rotations"] += 1
        original(camera, failure, wait_s, counted, note)

    supervisor.log_drop = log_drop
    inner = asyncio.Event()
    reason: list[str] = []

    async def watch() -> None:
        end = time.time() + seconds  # wall clock: the Mac may sleep
        while not inner.is_set():
            if stop.is_set():
                reason.append("stopped by hand")
            elif kill and kill.pulled.is_set():
                reason.append(f"kill switch ({kill.reason})")
            elif blocked := [
                c.source.id
                for c in supervisor.cameras
                if (c.health.reason or "") in ("status_403", "status_429")
            ]:
                reason.append(f"HTTP 403/429 on {', '.join(blocked)}")
            elif time.time() >= end:
                pass
            else:
                await asyncio.sleep(0.2)
                continue
            inner.set()

    began = time.monotonic()
    helper = asyncio.create_task(watch())
    try:
        await supervisor.run(inner)
    finally:
        inner.set()
        await cancel_and_wait([helper])
    if supervisor.gate.trip_reason and not reason:
        reason.append(f"server-side drop: {supervisor.gate.trip_reason}")
    stopped = reason[0] if reason else None
    return time.monotonic() - began, stopped, tally["rotations"], tally["counted"]


async def ramp(
    candidates: list[Source],
    settings: LiveSettings,
    ceiling: int,
    clean_minutes: float,
    pause_s: float,
    kill: KillSwitch | None = None,
    drop_log: Path | None = None,
    stop: asyncio.Event | None = None,
) -> RampState:
    state = RampState(ceiling=ceiling, clean_s=clean_minutes * 60)
    stop = stop or asyncio.Event()
    watcher = asyncio.create_task(kill.watch()) if kill else None
    try:
        while not state.done:
            chosen = pick_cameras(candidates, state.level + 1)
            lvl = state.start([s.id for s in chosen])
            streams = [s.model_copy(update={"mode": "stream"}) for s in chosen]
            log.info("ramp level %d: %s", lvl.level, ", ".join(lvl.cameras))
            seconds, reason, lvl.rotations, lvl.counted_drops = await run_level(
                streams, settings, clean_minutes * 60, kill, drop_log, stop
            )
            state.finish(seconds, reason)
            log.info("ramp level %d: %s", lvl.level, "clean" if lvl.clean else lvl.stop_reason)
            if not state.done:
                await asyncio.sleep(pause_s)
    finally:
        if watcher:
            await cancel_and_wait([watcher])
    return state


def write_report(
    state: RampState, out_dir: Path, settings: dict, when: datetime | None = None
) -> list[Path]:
    when = when or datetime.now(timezone.utc)
    stamp = when.astimezone().strftime("%Y-%m-%d")
    data = {
        "date": stamp,
        "finished_at": when.isoformat(timespec="seconds"),
        "ceiling": state.ceiling,
        "clean_minutes": round(state.clean_s / 60, 2),
        "levels": [asdict(lvl) for lvl in state.levels],
        "highest_clean_level": state.highest_clean,
        "recommended_budget": state.recommended,
        "stopped": state.stopped,
        "settings": settings,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    js = out_dir / f"ramp_{stamp}.json"
    js.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    rows = "\n".join(
        f"| {lvl.level} | {', '.join(f'`{c}`' for c in lvl.cameras)} | {lvl.seconds / 60:.1f} | "
        f"{'yes' if lvl.clean else 'no'} | {lvl.rotations} | {lvl.counted_drops} | "
        f"{lvl.stop_reason or ''} |"
        for lvl in state.levels
    )
    md = out_dir / f"ramp_{stamp}.md"
    md.write_text(
        f"""# Ramp test {stamp}

Generated by `python -m corridor_edge probe ramp`. Do not edit.

- **Finished:** {when.astimezone().strftime("%Y-%m-%d %H:%M")} (machine time)
- **Ceiling:** {state.ceiling} connections; a level is clean after {state.clean_s / 60:g} minutes
  without a server-side drop other than a normal session rotation.
- **Highest clean level:** {state.highest_clean}
- **Recommended connection budget:** **{state.recommended}** (highest clean level minus one,
  at least 1)
- **Stopped:** {state.stopped or "no, every level up to the ceiling was clean"}

| Level | Cameras | Minutes | Clean | Session rotations | Counted drops | Stopped because |
|---|---|---|---|---|---|---|
{rows}

The fleet refuses a budget above the recommendation (`gate.max_connections`).
""",
        encoding="utf-8",
    )
    return [md, js]
