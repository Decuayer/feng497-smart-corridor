"""Run lengths by the wall clock, and a hard limit on shutting down.

On macOS `time.monotonic()` stops while the machine sleeps (mach_absolute_time), so a
"60-minute" run on a laptop that sleeps can last all night. Durations therefore use the
wall clock, checked every few seconds.
"""

from __future__ import annotations

import asyncio
import faulthandler
import sys
import time
from collections.abc import Callable, Iterable
from typing import TextIO

SHUTDOWN_TIMEOUT_S = 60.0


async def stop_after(
    seconds: float,
    stop: asyncio.Event,
    clock: Callable[[], float] = time.time,
    tick_s: float = 5.0,
) -> None:
    """Set `stop` once `seconds` of wall-clock time have passed (or return when it is set)."""
    end = clock() + seconds
    while not stop.is_set():
        left = end - clock()
        if left <= 0:
            stop.set()
            return
        try:
            await asyncio.wait_for(stop.wait(), min(left, tick_s))
        except asyncio.TimeoutError:  # not the builtin on Python 3.10
            pass


class StopWithLimit(asyncio.Event):
    """The stop event of a run. Setting it arms a hard limit at once (no task has to run
    first, so a stuck event loop is covered too): unless `disarm()` is called within
    `shutdown_s`, every thread's stack goes to `dump_to` (stderr) and the process exits with
    code 1."""

    def __init__(self, shutdown_s: float = SHUTDOWN_TIMEOUT_S, dump_to: TextIO | None = None):
        super().__init__()
        self.shutdown_s, self.dump_to = shutdown_s, dump_to

    def set(self) -> None:
        if not self.is_set():
            faulthandler.dump_traceback_later(
                self.shutdown_s, exit=True, file=self.dump_to or sys.stderr
            )
        super().set()

    def disarm(self) -> None:
        faulthandler.cancel_dump_traceback_later()


async def cancel_and_wait(tasks: Iterable[asyncio.Task], retry_s: float = 0.5) -> None:
    """Cancel `tasks` and wait until all are done, cancelling again any that keep running.

    One cancel is not always enough: on Python 3.10 `asyncio.wait_for` drops a cancellation
    that arrives just as its inner future completes (bpo-42130, fixed in 3.12), and the task
    then carries on as if nothing happened.
    """
    pending = {task for task in tasks if not task.done()}
    while pending:
        for task in pending:
            task.cancel()
        _, pending = await asyncio.wait(pending, timeout=retry_s)
