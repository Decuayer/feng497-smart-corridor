"""Live ingestion: one task per stream, all behind one ServerGate.

Asyncio for the network, a thread per decode (OpenCV releases the GIL). Every task owns its
health machine and writes to its own latest-frame slot.
"""

import asyncio
import json
import logging
import random
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import cv2
import httpx
import numpy as np

from corridor_edge.cameras.state import RECHECK_AFTER, CameraStates, Outcome
from corridor_edge.health.machine import Change, HealthMachine
from corridor_edge.stream.failure import Failure, judge
from corridor_edge.stream.frozen import FrozenDetector
from corridor_edge.stream.reader import StreamTimeout, make_client, open_stream

from .config import LiveSettings, Source
from .gate import ServerGate
from .slots import LatestFrames

log = logging.getLogger("corridor_edge.live")

PREVIEW_PARTS = 3  # at most this many small pictures at the start are skipped


def decode(jpeg: bytes) -> np.ndarray | None:
    return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)


class CameraTask:
    def __init__(self, source: Source, live: "Supervisor") -> None:
        s = live.settings
        self.source, self.live = source, live
        self.health = HealthMachine(source.id, s.health, on_change=live.changed)
        self.frozen = FrozenDetector(window_s=s.freeze.window_s, eps=s.freeze.eps)
        self.decode_errors = 0
        self.connections = 0
        self.opened_at: float | None = None  # monotonic, when the current reply started
        self.frames_in_connection = 0

    async def run(self) -> None:
        period = 1 / self.source.hz
        while True:
            await self._wait_while_disabled()
            begin = time.monotonic()
            try:
                async with self.live.gate.connection():
                    self.health.connecting()
                    failure = await self._connect()
            except Exception:  # a bug in one camera must not stop the others
                log.exception("%s: unexpected error", self.source.id)
                failure = Failure("internal_error")
            if failure is None:
                await asyncio.sleep(max(0.0, begin + period - time.monotonic()))
                continue
            drop_wait = 0.0
            if failure.server_drop:
                self.live.gate.report_drop(self.source.id, failure.reason)
                drop_wait = self.live.drop_wait()
                self.live.log_drop(self, failure, drop_wait)
            if failure.reason == "status_429":
                self.live.gate.report_rate_limit(self.source.id)
            silent = failure.server_drop and not self.health.last_frame_at
            self._note(Outcome.NO_REPLY if silent else failure.outcome)
            self.live.frames.drop(self.source.id)
            if failure.blocked:
                self.health.stop(failure.reason)
                log.warning("%s: %s, not asked again in this run", self.source.id, failure.reason)
                return
            frozen = failure.reason in ("frozen", "timeout_inter_frame")
            delay = self.health.fail(failure.reason, frozen=frozen)
            # After a server-side drop never retry fast: a quick retry looked like a second drop.
            await asyncio.sleep(max(delay, drop_wait))

    def _note(self, outcome: Outcome | None) -> None:
        if outcome:
            now = datetime.now(timezone.utc)
            for camera_id in self.source.camera_ids:
                self.live.states.note(camera_id, outcome, now)
            self.live.on_state(self.live.states)

    async def _wait_while_disabled(self) -> None:
        for camera_id in self.source.camera_ids:
            now = datetime.now(timezone.utc)
            if self.live.states.skip(camera_id, now):
                state = self.live.states.cameras[camera_id]
                self.health.stop(f"disabled_{state.reason.value}")
                await asyncio.sleep((state.last_checked + RECHECK_AFTER - now).total_seconds())

    async def _connect(self) -> Failure | None:
        """Read until the stream ends. None = a snapshot was taken as planned."""
        s = self.live.settings
        began = time.monotonic()
        status, head, frames, error = None, b"", 0, None
        try:
            self.connections += 1
            self.opened_at, self.frames_in_connection = time.monotonic(), 0
            async with open_stream(self.live.client, self.source.url, s.stream) as stream:
                status = stream.status_code
                if status == 200:
                    try:
                        async for part in stream.parts():
                            frames += 1
                            self.frames_in_connection = frames
                            verdict = await self._part(part.jpeg, frames)
                            if verdict == "done":
                                return None
                            if verdict:
                                return Failure(verdict)
                    finally:
                        head = stream.head
        except (StreamTimeout, httpx.HTTPError) as exc:
            error = exc
        try:
            return judge(
                status=status,
                frames=frames,
                head=head,
                waited_s=time.monotonic() - began,
                slow_reply_s=s.stream.slow_reply_s,
                error=error,
            )
        finally:
            # The traceback points back to this frame, which holds `error`: without this the
            # dead connection (response, socket, locks) waits for a full garbage collection.
            error = None

    async def _part(self, jpeg: bytes, number: int) -> str | None:
        """None = keep reading, "done" = snapshot complete, anything else = failure reason."""
        snapshot = self.source.mode == "snapshot"
        now = time.monotonic()
        last = self.live.frames.peek(self.source.id)
        if not snapshot and last and now - last.received < 1 / self.source.hz:
            return None  # faster than wanted: not worth decoding
        image = await asyncio.to_thread(decode, jpeg)
        if image is None:
            self.decode_errors += 1
            return "decode_errors" if snapshot and number > PREVIEW_PARTS else None
        if image.shape[0] < self.live.settings.min_height and number <= PREVIEW_PARTS:
            return None
        self.frozen.update(now, jpeg, image)
        if self.frozen.is_frozen(now):
            return "frozen"
        self.live.frames.put(self.source.id, datetime.now(timezone.utc), now, image)
        first = self.health.last_frame_at is None or self.health.state.value == "STARTING"
        slow = not snapshot and self.health.fps_known and self.health.fps < self._min_fps()
        self.health.frame("low_fps" if slow else None)
        if first:
            self._note(Outcome.WORKS)
        return "done" if snapshot else None

    def _min_fps(self) -> float:
        # Pictures are thinned out to `hz`, so a slow target is not a slow camera.
        return min(self.live.settings.min_fps, self.source.hz) / 2


class Supervisor:
    def __init__(
        self,
        sources: list[Source],
        settings: LiveSettings,
        states: CameraStates | None = None,
        on_state: Callable[[CameraStates], None] = lambda states: None,
        on_health: Callable[[Change], None] = lambda change: None,
        drop_log: Path | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.settings = settings
        self.drop_log, self.rng = drop_log, rng or random.Random()
        self.drops = 0
        self.states, self.on_state, self.on_health = states or CameraStates(), on_state, on_health
        self.frames = LatestFrames()
        self.gate = ServerGate(settings.gate)
        self.client: httpx.AsyncClient | None = None
        self.cameras = [CameraTask(source, self) for source in sources]

    def changed(self, change: Change) -> None:
        log.info(
            "%s: %s -> %s%s",
            change.camera_id,
            change.old.value,
            change.new.value,
            f" ({change.reason})" if change.reason else "",
        )
        self.on_health(change)

    async def run(self, stop: asyncio.Event) -> None:
        """Until `stop` is set or the gate trips. Closes every connection before it returns."""
        async with make_client(self.settings.stream, self.settings.gate.max_connections) as client:
            self.client = client
            tasks = [asyncio.create_task(c.run(), name=c.source.id) for c in self.cameras]
            waiters = [asyncio.create_task(e.wait()) for e in (stop, self.gate.tripped)]
            waiters.append(asyncio.create_task(self._log_stats()))
            try:
                await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for task in (*tasks, *waiters):
                    task.cancel()
                await asyncio.gather(*tasks, *waiters, return_exceptions=True)
                for camera in self.cameras:
                    camera.health.stop("server_guard" if self.gate.tripped.is_set() else "shutdown")

    def drop_wait(self) -> float:
        r = self.settings.reconnect
        return r.after_drop_s + r.after_drop_jitter_s * self.rng.random()

    def log_drop(self, camera: CameraTask, failure: Failure, wait_s: float) -> None:
        """One JSON line per server-side drop, to see whether the server resets on a schedule."""
        self.drops += 1
        if self.drop_log is None:
            return
        now = time.monotonic()
        line = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "camera_id": camera.source.id,
            "mode": camera.source.mode,
            "reason": failure.reason,
            "stream_age_s": round(now - camera.opened_at, 2) if camera.opened_at else None,
            "pictures": camera.frames_in_connection,
            "connection": camera.connections,
            "wait_s": round(wait_s, 1),
            "stopping": self.gate.tripped.is_set(),
        }
        try:
            self.drop_log.parent.mkdir(parents=True, exist_ok=True)
            with self.drop_log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")
        except OSError:
            log.exception("could not write %s", self.drop_log.name)

    def stats(self) -> dict:
        return {
            "states": dict(Counter(c.health.state.value for c in self.cameras)),
            "fps": round(sum(c.health.fps for c in self.cameras), 2),
            "connections": self.gate.open_now,
            "opened_total": self.gate.opened_total,
            "overwritten": self.frames.overwritten,
            "memory_peak_mb": peak_memory_mb(),
        }

    async def _log_stats(self) -> None:
        while True:
            await asyncio.sleep(self.settings.stats_every_s)
            log.info("stats %s", " ".join(f"{k}={v}" for k, v in self.stats().items()))


def peak_memory_mb() -> float | None:
    try:
        import resource
        import sys
    except ImportError:  # Windows
        return None
    unit = 1 if sys.platform == "darwin" else 1024  # bytes on macOS, KiB on Linux
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit / 1e6, 1)
