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
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import cv2
import httpx
import numpy as np

from corridor_edge.cameras.state import RECHECK_AFTER, CameraStates, Outcome
from corridor_edge.health.machine import Change, HealthMachine
from corridor_edge.stream.failure import CLOSED, ROTATION, Failure, judge
from corridor_edge.stream.frozen import FrozenDetector, signature
from corridor_edge.stream.reader import StreamTimeout, make_client, open_stream

from ..timing import cancel_and_wait
from .config import LiveSettings, Source
from .gate import ServerGate
from .slots import LatestFrames

log = logging.getLogger("corridor_edge.live")

PREVIEW_PARTS = 3  # at most this many small pictures at the start are skipped
YIELDED = "yielded"  # a shared persistent stream gave its connection up on purpose


@dataclass(frozen=True)
class BurstFrame:
    captured_at: datetime  # UTC, arrival
    received: float  # monotonic
    image: np.ndarray


def snapshot_mode(source: Source) -> bool:
    return source.mode == "snapshot"


def difference(a: np.ndarray, b: np.ndarray) -> float:
    """Mean absolute grey-level difference of two signatures (as FrozenDetector)."""
    return float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean())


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
        # A session rotation waiting for the next connection to deliver a picture:
        # (gate clock at the close, reason). If that connection fails, the close counts too.
        self.pending_rotation: tuple[float, str] | None = None
        # Fleet: a persistent stream that shares the only connection holds it at most hold_s,
        # then gives it up for yield_s. None = keep it.
        self.hold_s: float | None = None
        self.yield_s: float = 0.0
        # Snapshot bursts: up to burst_frames full-size pictures, burst_spacing_s apart, within
        # burst_max_s. The fleet sets these; the old snapshot mode takes one picture.
        self.burst_frames, self.burst_max_s, self.burst_spacing_s = 1, 3.0, 0.0
        self.burst: list[BurstFrame] = []
        self.last_signature = None  # thumbnail of the last picture of the previous visit

    async def run(self) -> None:
        """A kept-open stream (or the old fixed-rate snapshot mode), until the run stops."""
        period = 1 / self.source.hz
        while not self.live.stopping:
            await self._wait_while_disabled()
            begin = time.monotonic()
            failure = await self.attempt()
            if failure is None:
                await asyncio.sleep(max(0.0, begin + period - time.monotonic()))
                continue
            if failure.reason == YIELDED:  # gave the shared connection to the snapshot cameras
                await asyncio.sleep(self.yield_s)
                continue
            wait = self.handle_failure(failure)
            if wait is None:
                return
            await asyncio.sleep(wait)

    async def attempt(self) -> Failure | None:
        """One connection through the gate. None = the snapshot or burst was taken."""
        try:
            async with self.live.gate.connection():
                self.health.connecting()
                return await self._connect()
        except asyncio.CancelledError:
            raise
        except Exception:  # a bug in one camera must not stop the others
            log.exception("%s: unexpected error", self.source.id)
            return Failure("internal_error")

    def handle_failure(self, failure: Failure, count: bool = True) -> float | None:
        """Health, drop log and the stop rule after a failed connection. Returns the seconds
        to wait before the next try, or None when this camera must not be asked again in this
        run (HTTP 403/429). `count=False`: a server-type failure that the fleet found to be
        this camera's own fault (the reference camera worked right after it)."""
        drop_wait = 0.0
        if self.pending_rotation:  # the reconnect after a rotation failed: it counts now
            at, reason = self.pending_rotation
            self.pending_rotation = None
            self.live.gate.report_drop(self.source.id, f"{reason}, then no reconnect", at)
        if self._is_rotation(failure):
            failure = Failure(ROTATION)
            self.pending_rotation = (self.live.gate.clock(), CLOSED)
            drop_wait = self.live.drop_wait(rotation=True)
            self.live.log_drop(self, failure, drop_wait, counted=False)
        elif failure.server_drop and count:
            self.live.gate.report_drop(self.source.id, failure.reason)
            drop_wait = self.live.drop_wait()
            self.live.log_drop(self, failure, drop_wait)
        elif failure.server_drop:
            self.live.log_drop(self, failure, 0.0, counted=False, note="camera_fault")
        if failure.reason == "status_429":
            self.live.gate.report_rate_limit(self.source.id)
        silent = failure.server_drop and not self.health.last_frame_at
        self._note(Outcome.NO_REPLY if silent else failure.outcome)
        self.live.frames.drop(self.source.id)
        if failure.blocked:
            self.health.stop(failure.reason)
            log.warning("%s: %s, not asked again in this run", self.source.id, failure.reason)
            return None
        frozen = failure.reason in ("frozen", "timeout_inter_frame")
        delay = self.health.fail(failure.reason, frozen=frozen)
        # After a server-side drop never retry fast: a quick retry looked like a second drop.
        return max(delay, drop_wait)

    def _is_rotation(self, failure: Failure) -> bool:
        """The server closed a stream that had run well for long enough (a session limit)."""
        if failure.reason != CLOSED or self.source.mode != "stream" or self.opened_at is None:
            return False
        age = time.monotonic() - self.opened_at
        return age >= self.live.settings.reconnect.rotation_min_age_s and (
            self.frames_in_connection > 0
        )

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
                                return self._burst_done()
                            if self._hold_over():
                                return Failure(YIELDED)
                            if verdict:
                                return Failure(verdict)
                    finally:
                        head = stream.head
        except (StreamTimeout, httpx.HTTPError) as exc:
            error = exc
        if self.burst and snapshot_mode(self.source):  # the server closed during the burst
            return self._burst_done()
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
        snapshot = snapshot_mode(self.source)
        now = time.monotonic()
        last = self.live.frames.peek(self.source.id)
        if not snapshot and last and now - last.received < 1 / self.source.hz:
            return None  # faster than wanted: not worth decoding
        if snapshot and self.burst and now - self.burst[-1].received < self.burst_spacing_s:
            return "done" if now - self.burst[0].received >= self.burst_max_s else None
        image = await asyncio.to_thread(decode, jpeg)
        if image is None:
            self.decode_errors += 1
            return "decode_errors" if snapshot and number > PREVIEW_PARTS else None
        if image.shape[0] < self.live.settings.min_height and number <= PREVIEW_PARTS:
            return None
        self.frozen.update(now, jpeg, image)
        if self.frozen.is_frozen(now):
            return "frozen"
        captured = datetime.now(timezone.utc)
        if snapshot:
            self.burst.append(BurstFrame(captured, now, image))
        else:
            self.live.frames.put(self.source.id, captured, now, image)
        if self.pending_rotation:
            self.pending_rotation = None
            log.info("%s: reconnected after a session rotation", self.source.id)
        first = self.health.last_frame_at is None or self.health.state.value == "STARTING"
        slow = not snapshot and self.health.fps_known and self.health.fps < self._min_fps()
        self.health.frame("low_fps" if slow else None)
        if first:
            self._note(Outcome.WORKS)
        if not snapshot:
            return None
        full = len(self.burst) >= self.burst_frames
        return "done" if full or now - self.burst[0].received >= self.burst_max_s else None

    def _hold_over(self) -> bool:
        return (
            self.hold_s is not None
            and self.opened_at is not None
            and time.monotonic() - self.opened_at >= self.hold_s
        )

    def _burst_done(self) -> Failure | None:
        """Hands the burst on. A burst whose pictures are all the same as each other and as
        the previous visit's last picture is a frozen camera."""
        burst, self.burst = self.burst, []
        if not burst:
            return None
        signatures = [signature(f.image) for f in burst]
        still = all(
            difference(a, b) < self.frozen.eps
            for a, b in zip(signatures, signatures[1:], strict=False)
        )
        same = self.last_signature is not None and (
            signatures[0].shape == self.last_signature.shape
            and difference(signatures[0], self.last_signature) < self.frozen.eps
        )
        self.last_signature = signatures[-1]
        if len(burst) > 1 and still and same:
            return Failure("frozen")
        self.live.burst_done(self.source, burst)
        return None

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
        self.stopping = False  # camera loops end at their next turn, even if a cancel is lost
        self.states, self.on_state, self.on_health = states or CameraStates(), on_state, on_health
        self.frames = LatestFrames()
        self.gate = ServerGate(settings.gate)
        self.client: httpx.AsyncClient | None = None
        self.cameras = [CameraTask(source, self) for source in sources]

    def burst_done(self, source: Source, burst: list["BurstFrame"]) -> None:
        """Without a fleet a snapshot is one picture in the camera's latest-frame slot."""
        last = burst[-1]
        self.frames.put(source.id, last.captured_at, last.received, last.image)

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
                self.stopping = True
                await cancel_and_wait([*tasks, *waiters])
                for camera in self.cameras:
                    camera.health.stop("server_guard" if self.gate.tripped.is_set() else "shutdown")

    def drop_wait(self, rotation: bool = False) -> float:
        """Seconds before reconnecting: short after a session rotation, long after a failure."""
        r = self.settings.reconnect
        if rotation:
            return r.after_rotation_s + r.after_rotation_jitter_s * self.rng.random()
        return r.after_drop_s + r.after_drop_jitter_s * self.rng.random()

    def log_drop(
        self,
        camera: CameraTask,
        failure: Failure,
        wait_s: float,
        counted: bool = True,
        note: str | None = None,
    ) -> None:
        """One JSON line per server-side drop, to see whether the server resets on a schedule.
        `counted`: whether it went to the stop rule (a session rotation does not, at first)."""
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
            "counted": counted,
            "stopping": self.gate.tripped.is_set(),
            **({"note": note} if note else {}),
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
