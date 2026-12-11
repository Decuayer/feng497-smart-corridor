"""Watch one stream for a few seconds and classify it."""

import asyncio
import hashlib
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone

import cv2
import httpx
import numpy as np

from corridor_edge.stream.frozen import FrozenDetector
from corridor_edge.stream.mjpeg import Part
from corridor_edge.stream.reader import OpenStream, StreamTimeout, open_stream

from .models import ProbeRecord, ProbeSettings, Result

BLOCKED_STATUS = (403, 429)


@dataclass
class Attempt:
    """One record plus what the runner needs to judge it (monotonic times)."""

    record: ProbeRecord
    picture: np.ndarray | None
    began: float
    ended: float
    first_at: float | None = None
    last_at: float | None = None


CHANNEL_DISABLED = "channel_disabled"  # the server's own message for this camera


def decode(jpeg: bytes) -> np.ndarray | None:
    return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)


def source_lag_s(part: Part, now: datetime) -> float | None:
    """ASSUMPTION: `Timestamp: 11.12.2026 16:40:42` is UTC, as observed on one camera."""
    try:
        stamp = datetime.strptime(part.headers.get("timestamp", ""), "%d.%m.%Y %H:%M:%S")
    except ValueError:
        return None
    return round((now - stamp.replace(tzinfo=timezone.utc)).total_seconds(), 1)


@dataclass
class Observation:
    settings: ProbeSettings
    opened_at: float
    detector: FrozenDetector = field(init=False)
    first_at: float | None = None
    sizes: list[int] = field(default_factory=list)
    shapes: Counter = field(default_factory=Counter)
    decode_errors: int = 0
    last_part: Part | None = None
    last_image: np.ndarray | None = None
    last_at: float | None = None
    lag_s: float | None = None

    def __post_init__(self) -> None:
        s = self.settings
        self.detector = FrozenDetector(window_s=s.freeze_static_s, eps=s.freeze_eps)

    def add(self, part: Part, image: np.ndarray | None, now: float) -> None:
        if image is None:
            self.decode_errors += 1
            return
        if self.first_at is None:
            self.first_at = now
        self.last_at = now
        self.sizes.append(len(part.jpeg))
        self.shapes[image.shape[:2]] += 1
        self.detector.update(now, part.jpeg, image)
        self.last_part, self.last_image = part, image
        self.lag_s = source_lag_s(part, datetime.now(timezone.utc))


async def _watch(stream: OpenStream, obs: Observation) -> str | None:
    """Fill `obs` until the watch time is over. Returns why it ended early, or None."""

    async def consume() -> None:
        async for part in stream.parts():
            image = await asyncio.to_thread(decode, part.jpeg)
            obs.add(part, image, time.monotonic())
            if obs.first_at is not None and not watching.done():
                watching.set_result(None)

    watching: asyncio.Future = asyncio.get_running_loop().create_future()
    task = asyncio.create_task(consume())
    try:
        await asyncio.wait({task, watching}, return_when=asyncio.FIRST_COMPLETED)
        if not task.done():
            await asyncio.wait({task}, timeout=obs.settings.observe_s)
        if not task.done():
            return None
        error = task.exception()
        if error is None:
            return "closed_by_server"
        if isinstance(error, StreamTimeout) and error.stage == "inter_frame":
            return "no_new_parts"
        raise error
    finally:
        watching.cancel()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def classify(record: ProbeRecord, obs: Observation, ended: str | None, now: float) -> None:
    s = obs.settings
    record.decode_errors = obs.decode_errors
    if obs.first_at is None:
        record.result = Result.DECODE_ERROR if obs.decode_errors else Result.NO_FRAMES
        record.reason = ended
        return
    observed = max(now - obs.first_at, 1e-3)
    record.first_frame_s = round(obs.first_at - obs.opened_at, 2)
    record.observed_s = round(observed, 1)
    record.frames = len(obs.sizes)
    record.fps = round(len(obs.sizes) / observed, 1)
    # The first part is a small preview, so take the most common size, then the larger one.
    record.height, record.width = max(obs.shapes, key=lambda k: (obs.shapes[k], k))
    record.mean_jpeg_bytes = round(sum(obs.sizes) / len(obs.sizes))
    record.static_s = round(obs.detector.static_s(now), 1)
    record.max_diff = round(obs.detector.max_diff, 2)
    record.last_sha1 = hashlib.sha1(obs.last_part.jpeg, usedforsecurity=False).hexdigest()
    record.source_lag_s = obs.lag_s
    record.frozen_suspected = obs.detector.is_frozen(now)

    total = len(obs.sizes) + obs.decode_errors
    if record.frozen_suspected:  # the runner makes it FROZEN if the previous round agrees
        record.result, record.reason = Result.DEGRADED, "frozen_unconfirmed"
    elif ended == "closed_by_server":
        record.result, record.reason = Result.DEGRADED, ended
    elif obs.decode_errors / total > s.max_decode_error_ratio:
        record.result, record.reason = Result.DEGRADED, "decode_errors"
    elif record.fps < s.min_fps:
        record.result, record.reason = Result.DEGRADED, "low_fps"
    elif record.height < s.min_height:
        record.result, record.reason = Result.DEGRADED, "low_resolution"
    else:
        record.result = Result.ONLINE


async def probe_stream(
    client: httpx.AsyncClient,
    url: str,
    camera_ids: list[str],
    round_no: int,
    settings: ProbeSettings,
) -> Attempt:
    """Watch one stream. Network problems become results, not exceptions."""
    record = ProbeRecord(
        round=round_no,
        camera_ids=camera_ids,
        started_at=datetime.now(timezone.utc),
        result=Result.NO_FRAMES,
    )
    began = time.monotonic()
    obs = Observation(settings, began)
    ended = None
    head = b""

    async def run() -> None:
        nonlocal ended, head
        async with open_stream(client, url, settings.stream) as stream:
            record.http_status = stream.status_code
            record.content_type = stream.content_type
            if stream.status_code != 200:
                return
            try:
                ended = await _watch(stream, obs)
            finally:
                record.bytes_received = stream.bytes_received
                record.boundary_scan = stream.parser.scanning
                head = stream.head

    try:
        await asyncio.wait_for(run(), settings.budget_s)
    except StreamTimeout as exc:
        record.error_class = f"timeout_{exc.stage}"
    except asyncio.TimeoutError:
        record.error_class = "timeout_budget"
    except httpx.HTTPError as exc:  # only the class: the message may contain the URL
        tls = "CERTIFICATE_VERIFY_FAILED" in str(exc)
        record.error_class = "TlsCertificateError" if tls else type(exc).__name__

    if record.http_status not in (None, 200):
        record.result, record.reason = Result.HTTP_ERROR, f"status_{record.http_status}"
        return Attempt(record, None, began, time.monotonic())
    now = time.monotonic()
    classify(record, obs, ended, now)
    if obs.first_at is None and record.error_class and not obs.decode_errors:
        if record.error_class == "timeout_first_frame":
            record.result = Result.NO_FRAMES
        elif record.error_class.startswith("timeout_"):
            record.result = Result.TIMEOUT
        else:
            record.result = Result.HTTP_ERROR
    elif record.result is Result.ONLINE and record.error_class not in (None, "timeout_budget"):
        record.result, record.reason = Result.DEGRADED, "connection_lost"
    if obs.first_at is None and b"Channel is disabled" in head:
        record.reason = CHANNEL_DISABLED
    return Attempt(record, obs.last_image, began, now, obs.first_at, obs.last_at)
