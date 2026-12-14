"""The only way to the camera server: limits connections and stops everything on trouble."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from pydantic import BaseModel, ConfigDict, Field

from corridor_edge.stream.failure import DropWatch

log = logging.getLogger("corridor_edge.gate")


class GateSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # One connection is the only setting that has run without a server-side drop. It is the
    # fleet's global connection budget: above 1 only as far as a ramp test proved it
    # (reports/probe/ramp_*.json, docs/decisions/0007-camera-fleet.md).
    max_connections: int = Field(1, ge=1, le=16)
    connect_gap_s: float = Field(5.0, ge=0, description="closed (or opened) to next open")
    # Stop all live connections after server-type failures on this many different cameras ...
    stop_cameras: int = Field(2, ge=1)
    # ... or this many of one camera (the persistent stream), within stop_window_s.
    stop_same_camera: int = Field(2, ge=1)
    stop_window_s: float = Field(300.0, gt=0)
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
        self._watch = DropWatch(
            settings.stop_window_s, settings.stop_cameras, settings.stop_same_camera
        )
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

    def report_drop(self, camera_id: str, reason: str, at: float | None = None) -> None:
        """`at`: when it happened (this gate's clock), if earlier than now."""
        log.warning("server-type failure at %s (%s)", camera_id, reason)
        if why := self._watch.add(self.clock() if at is None else at, camera_id):
            self._trip(why)

    def report_rate_limit(self, camera_id: str) -> None:
        self._limited.add(camera_id)
        if len(self._limited) >= self.settings.rate_limit_cameras:
            self._trip(f"HTTP 429 on {len(self._limited)} cameras")

    def trip(self, reason: str) -> None:
        """Stop every live connection for good (kill switch, fleet safety nets)."""
        self._trip(reason)

    def recent_failures(self) -> list[str]:
        """Cameras with a counted server-type failure inside the stop window."""
        return self._watch.recent()

    def _trip(self, reason: str) -> None:
        if not self.tripped.is_set():
            self.trip_reason = reason
            log.error("live connections stopped: %s", reason)
            self.tripped.set()
