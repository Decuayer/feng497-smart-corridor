"""One daytime picture per camera, for drawing lanes with `roi-tool --image` (local only).

Runs through the fleet's own machinery (budget, pauses, reference checks, stop rules, kill
switch): every camera, persistent ones included, gets exactly one snapshot visit.
"""

from __future__ import annotations

import asyncio
import math
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2

from corridor_edge.cameras.state import CameraStates
from corridor_edge.ingest.config import LiveSettings, Source
from corridor_edge.ingest.supervisor import BurstFrame

from .killswitch import KillSwitch
from .models import FleetPlan
from .runner import FleetSupervisor

IZMIR = ZoneInfo("Europe/Istanbul")


def daylight_now(now: datetime | None = None) -> bool:
    """09:00-16:00 Izmir time: light enough for lane drawing."""
    local = (now or datetime.now(timezone.utc)).astimezone(IZMIR)
    return 9 <= local.hour < 16


async def capture_all(
    sources: list[Source],
    settings: LiveSettings,
    plan: FleetPlan,
    out_dir: Path,
    states: CameraStates | None = None,
    on_state=lambda states: None,
    drop_log: Path | None = None,
    kill: KillSwitch | None = None,
    stop: asyncio.Event | None = None,
    frames: int = 1,
) -> tuple[dict[str, Path], str | None]:
    """{camera id: last saved picture} and why it stopped early (None = every camera was asked)."""
    saved: dict[str, Path] = {}
    once = [s.model_copy(update={"mode": "snapshot"}) for s in sources]
    fleet = settings.fleet.model_copy(
        update={"burst": settings.fleet.burst.model_copy(update={"frames": frames})}
    )
    one_round = settings.model_copy(update={"fleet": fleet})

    def keep(source: Source, burst: list[BurstFrame]) -> None:
        for picture in burst:
            stamp = picture.captured_at.strftime("%Y%m%dT%H%M%SZ")
            path = out_dir / source.id / f"{stamp}.jpg"
            path.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(path), picture.image)
            saved[source.id] = path

    supervisor = FleetSupervisor(
        once, one_round, plan, states, on_state, on_burst=keep, drop_log=drop_log, kill=kill
    )
    # Everybody once, probation or not (a person asked for it), then stop.
    for slot in supervisor.rotation.slots.values():
        slot.probation = False
    done = asyncio.Event()
    stop = stop or asyncio.Event()

    async def until_all_asked() -> None:
        while not stop.is_set():
            slots = supervisor.rotation.slots.values()
            if all(s.successes + s.failures >= 1 or math.isinf(s.not_before) for s in slots):
                break
            await asyncio.sleep(0.2)
        done.set()

    helper = asyncio.create_task(until_all_asked())
    try:
        await supervisor.run(done)
    finally:
        helper.cancel()
    return saved, supervisor.gate.trip_reason
