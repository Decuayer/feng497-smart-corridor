"""Run lengths by the wall clock, and the hard shutdown limit."""

import asyncio
import subprocess
import sys
import textwrap
import time

from corridor_edge.timing import stop_after


async def test_stop_after_follows_the_wall_clock_across_a_sleep():
    # The machine "sleeps" for an hour after the first reading: the monotonic clock would not
    # notice, the wall clock does.
    readings = iter([1000.0, 4600.0])
    stop = asyncio.Event()
    began = time.monotonic()
    await stop_after(60, stop, clock=lambda: next(readings, 4600.0), tick_s=0.01)
    assert stop.is_set()
    assert time.monotonic() - began < 1


async def test_stop_after_returns_when_stopped_elsewhere():
    stop = asyncio.Event()
    task = asyncio.create_task(stop_after(3600, stop, tick_s=0.01))
    await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, 1)


RUNNER = """
import asyncio, sys, time
from corridor_edge.cli import _until_signal

class Runner:
    async def run(self, stop):
        await stop.wait()
        if sys.argv[1] == "hang":
            time.sleep(30)  # blocks the event loop too: only the hard limit can end this
        print("stopped cleanly", flush=True)

asyncio.run(_until_signal(Runner(), seconds=0.2, shutdown_s=1))
time.sleep(1.5)  # the limit must be cancelled after a clean shutdown
print("exited cleanly", flush=True)
"""


def _run(mode: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(RUNNER), mode],
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_a_hanging_shutdown_is_ended_with_stacks_and_exit_code_1():
    began = time.monotonic()
    result = _run("hang")
    assert result.returncode == 1
    assert time.monotonic() - began < 10
    assert "Timeout" in result.stderr and "run" in result.stderr  # faulthandler's stack dump
    assert "stopped cleanly" not in result.stdout


def test_a_clean_shutdown_is_not_killed_later():
    result = _run("clean")
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["stopped", "cleanly", "exited", "cleanly"]


async def test_cancel_and_wait_survives_a_lost_cancellation():
    # What Python 3.10's asyncio.wait_for can do (bpo-42130): the first cancel is swallowed.
    from corridor_edge.timing import cancel_and_wait

    swallowed = []

    async def stubborn():
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            swallowed.append(True)
        await asyncio.sleep(30)

    task = asyncio.create_task(stubborn())
    await asyncio.sleep(0)
    began = time.monotonic()
    await cancel_and_wait([task], retry_s=0.05)
    assert task.cancelled() and swallowed == [True]
    assert time.monotonic() - began < 1
