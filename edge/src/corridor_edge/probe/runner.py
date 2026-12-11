"""Probe rounds: capped concurrency, one connection per unique stream, resumable."""

import asyncio
import logging
import os
import random
import time
from collections.abc import Callable
from datetime import datetime, timezone

import numpy as np

from corridor_edge.stream.reader import make_client

from .camera import BLOCKED_STATUS, CHANNEL_DISABLED, Attempt, probe_stream
from .models import ProbeRecord, ProbeSettings, Result, RoundRecord
from .store import RunMeta, RunStore

log = logging.getLogger("corridor_edge.probe")

OnPicture = Callable[[ProbeRecord, np.ndarray], None]


class RateLimited(RuntimeError):
    """The server answered 429 on several cameras: stop the whole run."""


def confirm_frozen(record: ProbeRecord, previous: ProbeRecord | None, max_age_s: float) -> None:
    if not (record.frozen_suspected and previous and previous.frozen_suspected):
        return
    if not (record.conclusive and previous.conclusive):
        return
    if (record.started_at - previous.started_at).total_seconds() <= max_age_s:
        record.result, record.reason = Result.FROZEN, None


class ServerOutage(RuntimeError):
    """The server closed several streams: stop, because our own load may be the reason."""


def suspect_window(a: Attempt, margin_s: float) -> tuple[float, float] | None:
    """When this attempt went wrong in a way that a server outage also explains, else None."""
    r = a.record
    if r.reason == CHANNEL_DISABLED or (r.http_status or 200) not in (200, 500, 502, 503, 504):
        return None  # the server answered about this very camera
    if r.result is Result.DECODE_ERROR:
        return None
    if r.reason in ("closed_by_server", "connection_lost"):
        # An outage starts by closing every stream, so only what happens afterwards counts.
        return a.ended, a.ended + 2 * margin_s
    if a.first_at is None:
        return a.began - margin_s, a.ended + margin_s
    if a.ended - a.last_at > 2 * margin_s:  # went silent
        return a.last_at, a.ended
    return None


def is_conclusive(a: Attempt, others: list[Attempt], margin_s: float) -> bool:
    """True if other streams delivered frames during at least half of the suspect time."""
    if (window := suspect_window(a, margin_s)) is None:
        return True
    start, end = window
    spans = sorted(
        (max(start, o.first_at), min(end, o.last_at))
        for o in others
        if o is not a and o.first_at is not None
    )
    covered, upto = 0.0, start
    for lo, hi in spans:
        if hi > max(lo, upto):
            covered += hi - max(lo, upto)
            upto = hi
    return covered >= 0.5 * (end - start)


def load_average() -> float | None:
    return round(os.getloadavg()[0], 1) if hasattr(os, "getloadavg") else None


async def probe_round(
    streams: list[tuple[str, list[str]]],
    round_no: int,
    store: RunStore,
    settings: ProbeSettings,
    on_picture: OnPicture | None = None,
) -> RoundRecord:
    started = datetime.now(timezone.utc)
    previous = {tuple(r.camera_ids): r for r in store.complete_records() if r.round == round_no - 1}
    blocked = store.blocked()
    todo = [s for s in streams if not blocked.intersection(s[1])]
    # Another order every round, so that a server outage does not always hit the same cameras.
    random.Random(round_no).shuffle(todo)
    slots = asyncio.Semaphore(settings.concurrency)
    limited = {i for r in store.records if r.http_status == 429 for i in r.camera_ids[:1]}

    inconclusive: list[str] = []
    cut: set[str] = set()

    def halted() -> bool:
        return (
            len(limited) >= settings.stop_after_rate_limited
            or len(cut) >= settings.stop_after_cut_streams
        )

    async with make_client(settings.stream, settings.concurrency) as client:

        async def watch(url: str, ids: list[str]) -> Attempt | None:
            if halted():
                return None
            attempt = await probe_stream(client, url, ids, round_no, settings)
            if attempt.record.reason == "closed_by_server":
                cut.add(ids[0])
            if (status := attempt.record.http_status) in BLOCKED_STATUS:
                log.warning("%s: HTTP %s, not asked again", ids[0], status)
                # Saved at once: a restart must not ask this camera again either.
                store.append(attempt.record)
                if status == 429:
                    limited.add(ids[0])
            return attempt

        async def one(url: str, ids: list[str]) -> Attempt | None:
            async with slots:
                return await watch(url, ids)

        async def reference(url: str, ids: list[str], stop: asyncio.Event) -> None:
            """Keeps a known-good stream running (in one of the slots) while others are retried."""
            async with slots:
                while not stop.is_set():
                    attempt = await watch(url, ids)
                    if attempt is None or attempt.record.http_status in BLOCKED_STATUS:
                        return
                    attempt.picture = None
                    seen.append(attempt)
                    await asyncio.sleep(0.2)

        seen: list[Attempt] = []  # every attempt of this round, as evidence for the others
        urls = {tuple(ids): url for url, ids in todo}
        pending = todo
        for number in range(1, settings.attempts + 1):
            good = next((a.record.camera_ids for a in seen if a.record.result is Result.ONLINE), [])
            stop = asyncio.Event()
            keeper = [asyncio.create_task(reference(urls[tuple(good)], good, stop))] if good else []
            try:
                batch = [a for a in await asyncio.gather(*(one(*s) for s in pending)) if a]
                stop.set()
                await asyncio.gather(*keeper)
            finally:
                for task in keeper:
                    task.cancel()
            seen += batch
            pending = []
            for attempt in batch:
                record = attempt.record
                record.attempt = number
                record.conclusive = is_conclusive(attempt, seen, settings.outage_margin_s)
                if record.http_status in BLOCKED_STATUS:
                    continue  # already saved
                if not record.conclusive and number < settings.attempts and not halted():
                    pending.append((urls[tuple(record.camera_ids)], record.camera_ids))
                    continue
                confirm_frozen(
                    record, previous.get(tuple(record.camera_ids)), settings.confirm_max_age_s
                )
                if not record.conclusive:
                    inconclusive.extend(record.camera_ids)
                store.append(record)
                if attempt.picture is not None and on_picture:
                    await asyncio.to_thread(on_picture, record, attempt.picture)
            for attempt in batch:
                attempt.picture = None
            if not pending or halted():
                break
            log.info("server outage suspected: %d streams will be tried again", len(pending))
            await asyncio.sleep(settings.retry_pause_s)

    if len(limited) >= settings.stop_after_rate_limited:
        raise RateLimited(f"HTTP 429 on {len(limited)} cameras: run stopped, do not restart it now")
    summary = RoundRecord(
        round=round_no,
        started_at=started,
        finished_at=datetime.now(timezone.utc),
        load_avg_1m=load_average(),
        streams=len(todo),
        inconclusive=sorted(inconclusive),
        skipped_blocked=sorted(blocked),
    )
    store.append(summary)
    if len(cut) >= settings.stop_after_cut_streams:
        raise ServerOutage(
            f"the server closed {len(cut)} streams in round {round_no}: run stopped, because our "
            "load may be the reason. Results so far: probe-summary"
        )
    return summary


async def run_probe(
    streams: list[tuple[str, list[str]]],
    meta: RunMeta,
    store: RunStore,
    settings: ProbeSettings,
    on_picture: OnPicture | None = None,
) -> None:
    """Runs the rounds that are still missing. A round that was interrupted starts again."""
    first = max((r.round for r in store.rounds), default=0) + 1
    if first > meta.rounds:
        log.info("run %s is already complete (%d rounds)", meta.run_id, meta.rounds)
        return
    if first > 1:
        log.info("run %s continues with round %d of %d", meta.run_id, first, meta.rounds)
    for round_no in range(first, meta.rounds + 1):
        # Wall clock on purpose: the monotonic clock stops while a Mac sleeps.
        begin = time.time()
        done = await probe_round(streams, round_no, store, settings, on_picture)
        took = (done.finished_at - done.started_at).total_seconds()
        counts: dict[str, int] = {}
        for r in store.complete_records():
            if r.round == round_no:
                key = r.result.value if r.conclusive else "inconclusive"
                counts[key] = counts.get(key, 0) + 1
        log.info(
            "round %d/%d: %s (%.0f s, load %s)",
            round_no,
            meta.rounds,
            ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "nothing probed",
            took,
            done.load_avg_1m,
        )
        if round_no < meta.rounds and meta.repeat_every_s:
            while (left := begin + meta.repeat_every_s - time.time()) > 0:
                await asyncio.sleep(min(left, 30))
