"""Probe rounds: one connection at a time, with pauses, resumable.

The limits are strict on purpose: with four connections the camera server dropped every stream
several times (reports/probe/izbb_summary_2026-12-11.md).
"""

import asyncio
import logging
import os
import random
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from corridor_edge.cameras.state import CameraStates, Outcome
from corridor_edge.stream.failure import BLOCKED_STATUS, CHANNEL_DISABLED, NO_REPLY, DropWatch
from corridor_edge.stream.reader import make_client

from .camera import probe_stream
from .models import ProbeRecord, ProbeSettings, Result, RoundRecord
from .store import RunMeta, RunStore

log = logging.getLogger("corridor_edge.probe")

OnPicture = Callable[[ProbeRecord, np.ndarray], None]


class RateLimited(RuntimeError):
    """The server answered 429 on several cameras: stop the whole run."""


class ServerDrop(RuntimeError):
    """The server dropped a stream or did not answer: stop, our load may be the reason."""


def confirm_frozen(record: ProbeRecord, previous: ProbeRecord | None, max_age_s: float) -> None:
    if not (record.frozen_suspected and previous and previous.frozen_suspected):
        return
    if not (record.conclusive and previous.conclusive):
        return
    if (record.started_at - previous.started_at).total_seconds() <= max_age_s:
        record.result, record.reason = Result.FROZEN, None


def outcome_of(record: ProbeRecord) -> Outcome | None:
    """What the attempt says about the camera itself, or None."""
    if record.reason == CHANNEL_DISABLED:
        return Outcome.CHANNEL_DISABLED
    if record.reason == NO_REPLY:
        return Outcome.NO_REPLY
    return Outcome.WORKS if record.frames and record.conclusive else None


def load_average() -> float | None:
    return round(os.getloadavg()[0], 1) if hasattr(os, "getloadavg") else None


class RoundGap:
    """At most one round per `gap_s`, over all runs. Wall clock: it must survive sleep."""

    def __init__(self, path: Path, gap_s: float) -> None:
        self.path, self.gap_s = path, gap_s

    async def wait(self) -> None:
        announced = False
        while (left := self._left()) > 0:
            if not announced:
                log.info(
                    "at most one round per %.0f min: waiting %.0f min", self.gap_s / 60, left / 60
                )
                announced = True
            await asyncio.sleep(min(left, 30))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(str(time.time()), encoding="utf-8")

    def _left(self) -> float:
        try:
            last = float(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0.0
        return min(last + self.gap_s - time.time(), self.gap_s)


async def probe_round(
    streams: list[tuple[str, list[str]]],
    round_no: int,
    store: RunStore,
    settings: ProbeSettings,
    on_picture: OnPicture | None = None,
    states: CameraStates | None = None,
    on_state: Callable[[CameraStates], None] | None = None,
) -> RoundRecord:
    started = datetime.now(timezone.utc)
    previous = {tuple(r.camera_ids): r for r in store.complete_records() if r.round == round_no - 1}
    blocked = store.blocked()
    limited = {r.camera_ids[0] for r in store.records if r.http_status == 429}
    states = states or CameraStates()
    skipped = sorted(i for _, ids in streams for i in ids if states.skip(i, started))
    todo = [s for s in streams if not blocked.intersection(s[1]) and not set(skipped) & set(s[1])]
    watch = DropWatch(settings.stop_window_s, settings.stop_cameras, same_camera=10**9)
    stop_reason: str | None = None
    reference = next((s for s in streams if settings.reference_id in s[1]), None)
    queue = list(todo)

    async with make_client(settings.stream, max_connections=1) as client:
        number = 0
        while queue and stop_reason is None:
            if len(limited) >= settings.stop_after_rate_limited:
                break
            url, ids = queue.pop(0)
            if number:
                await asyncio.sleep(settings.pause_s)
            number += 1
            attempt = await probe_stream(client, url, ids, round_no, settings)
            record = attempt.record
            confirm_frozen(record, previous.get(tuple(ids)), settings.confirm_max_age_s)
            store.append(record)
            log.info("%s: %s %s", ids[0], record.result.value, record.reason or "")
            if attempt.server_drop:
                stop_reason = watch.add(time.monotonic(), ids[0])
                if reference and reference[1] != ids and stop_reason is None:
                    queue = [reference, *[s for s in queue if s != reference]]
            if record.http_status in BLOCKED_STATUS:
                log.warning("%s: HTTP %s, not asked again", ids[0], record.http_status)
                if record.http_status == 429:
                    limited.add(ids[0])
            outcome = outcome_of(record)
            if attempt.server_drop and not record.frames:
                outcome = Outcome.NO_REPLY  # this camera alone: marked failed, not the server
            if outcome:
                for camera_id in ids:
                    states.note(camera_id, outcome, record.started_at)
                if on_state:
                    on_state(states)
            if attempt.picture is not None and on_picture:
                await asyncio.to_thread(on_picture, record, attempt.picture)

    if len(limited) >= settings.stop_after_rate_limited:
        raise RateLimited(f"HTTP 429 on {len(limited)} cameras: run stopped, do not restart it now")
    summary = RoundRecord(
        round=round_no,
        started_at=started,
        finished_at=datetime.now(timezone.utc),
        load_avg_1m=load_average(),
        streams=len(todo),
        inconclusive=watch.recent() if stop_reason else [],
        skipped_blocked=sorted(blocked),
        skipped_disabled=skipped,
    )
    store.append(summary)
    if stop_reason:
        raise ServerDrop(f"{stop_reason}: run stopped, the server may be in trouble")
    return summary


async def run_probe(
    streams: list[tuple[str, list[str]]],
    meta: RunMeta,
    store: RunStore,
    settings: ProbeSettings,
    on_picture: OnPicture | None = None,
    states: CameraStates | None = None,
    on_state: Callable[[CameraStates], None] | None = None,
    gap: RoundGap | None = None,
    keep_order: bool = True,
) -> None:
    """Runs the rounds that are still missing. A round that was interrupted starts again."""
    first = max((r.round for r in store.rounds), default=0) + 1
    if first > meta.rounds:
        log.info("run %s is already complete (%d rounds)", meta.run_id, meta.rounds)
        return
    if first > 1:
        log.info("run %s continues with round %d of %d", meta.run_id, first, meta.rounds)
    for round_no in range(first, meta.rounds + 1):
        if gap:
            await gap.wait()
        # Wall clock on purpose: the monotonic clock stops while a Mac sleeps.
        begin = time.time()
        order = list(streams)
        if not keep_order:  # so that a stopped round does not always miss the same cameras
            random.Random(round_no).shuffle(order)
        done = await probe_round(
            order, round_no, store, settings, on_picture, states=states, on_state=on_state
        )
        counts = Counter(r.result.value for r in store.complete_records() if r.round == round_no)
        log.info(
            "round %d/%d: %s (%.0f s, %d disabled cameras skipped, load %s)",
            round_no,
            meta.rounds,
            ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "nothing probed",
            (done.finished_at - done.started_at).total_seconds(),
            len(done.skipped_disabled),
            done.load_avg_1m,
        )
        if round_no < meta.rounds and meta.repeat_every_s:
            while (left := begin + meta.repeat_every_s - time.time()) > 0:
                await asyncio.sleep(min(left, 30))
