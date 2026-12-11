"""The only way to the camera server: limits connections and stops everything on trouble."""

import asyncio
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from pydantic import BaseModel, ConfigDict, Field

log = logging.getLogger("corridor_edge.gate")


class GateSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # One connection is the only setting that has run without a server-side drop.
    max_connections: int = Field(1, ge=1, le=16)
    connect_gap_s: float = Field(5.0, ge=0, description="closed (or opened) to next open")
    drop_limit: int = Field(2, ge=1)
    drop_window_s: float = Field(300.0, gt=0)  # ASSUMPTION: "a short window"
    rate_limit_cameras: int = Field(3, ge=1, description="429 on this many cameras = stop")


class ServerGate:
    """Trips once and stays tripped: only a person should decide to connect again."""

    def __init__(self, settings: GateSettings, clock: Callable[[], float] = time.monotonic) -> None:
        self.settings, self.clock = settings, clock
        self.tripped = asyncio.Event()
        self.trip_reason: str | None = None
        self.open_now = self.open_max = self.opened_total = 0
        self._slots = asyncio.Semaphore(settings.max_connections)
        self._turn = asyncio.Lock()
        self._last_activity: float | None = None
        self._drops: deque[tuple[float, str]] = deque()
        self._limited: set[str] = set()

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[None]:
        """Waits for a free slot and for the pause after the last open or close."""
        async with self._slots:
            async with self._turn:
                while (left := self._gap_left()) > 0:
                    await asyncio.sleep(left)
                self._last_activity = self.clock()
            self.open_now += 1
            self.opened_total += 1
            self.open_max = max(self.open_max, self.open_now)
            try:
                yield
            finally:
                self.open_now -= 1
                self._last_activity = self.clock()

    def _gap_left(self) -> float:
        if self._last_activity is None:
            return 0.0
        return self._last_activity + self.settings.connect_gap_s - self.clock()

    def report_drop(self, camera_id: str, reason: str) -> None:
        now = self.clock()
        self._drops.append((now, camera_id))
        while self._drops[0][0] < now - self.settings.drop_window_s:
            self._drops.popleft()
        log.warning("server-side drop at %s (%s)", camera_id, reason)
        if len(self._drops) >= self.settings.drop_limit:
            names = ", ".join(sorted({c for _, c in self._drops}))
            self._trip(f"{len(self._drops)} server-side drops within the window ({names})")

    def report_rate_limit(self, camera_id: str) -> None:
        self._limited.add(camera_id)
        if len(self._limited) >= self.settings.rate_limit_cameras:
            self._trip(f"HTTP 429 on {len(self._limited)} cameras")

    def _trip(self, reason: str) -> None:
        if not self.tripped.is_set():
            self.trip_reason = reason
            log.error("live connections stopped: %s", reason)
            self.tripped.set()
