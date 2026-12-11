#!/usr/bin/env python3
"""Offline soak test of the live supervisor against the fake camera server. No real camera.

    .venv/bin/python scripts/soak_offline.py --minutes 10

The fake server runs in its own process, so the memory figures are the supervisor's alone. The
run ends with SIGTERM, like a real one. Exit code 1 = a check failed.
"""

import argparse
import asyncio
import logging
import multiprocessing
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from conftest import make_jpeg  # noqa: E402
from fake_mjpeg import FakeMjpegServer  # noqa: E402

from corridor_edge.cli import _until_signal  # noqa: E402
from corridor_edge.ingest.config import LiveSettings, Source  # noqa: E402
from corridor_edge.ingest.supervisor import Supervisor  # noqa: E402

# 4 permanent streams and 9 snapshot cameras: more load than the real limits ever allow.
STREAMS = ["normal", "normal", "drop_after_n", "frozen"]
SNAPSHOTS = ["normal"] * 5 + ["garbage", "http_500", "empty", "stall"]


def serve(pipe) -> None:
    async def main() -> None:
        size = (800, 480)
        fake = FakeMjpegServer(
            make_jpeg(0, (240, 135)), [make_jpeg(0, size, seed=i) for i in range(40)], 0.08
        )
        await fake.start()
        pipe.send(fake.port)
        while True:  # the whole server goes down for 10 s in every 2 minutes
            await asyncio.sleep(110)
            fake.down = True
            await asyncio.sleep(10)
            fake.down = False

    asyncio.run(main())


def memory_mb() -> float:
    """On macOS the footprint: under load, RSS shrinks because memory gets compressed."""
    if sys.platform == "darwin":
        out = subprocess.run(["footprint", str(os.getpid())], capture_output=True, text=True)
        value, unit = re.search(r"Footprint: ([\d.]+) (KB|MB|GB)", out.stdout).groups()
        return float(value) * {"KB": 1 / 1024, "MB": 1, "GB": 1024}[unit]
    out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True)
    return int(out.stdout) / 1024


async def soak(port: int, minutes: float) -> bool:
    settings = LiveSettings.model_validate(
        {
            "gate": {
                "max_connections": 6,
                "connect_gap_s": 0,
                "stop_cameras": 10**9,
                "stop_same_camera": 10**9,
            },
            "freeze": {"window_s": 5},
            "health": {"backoff_cap_s": 10, "circuit_retry_s": 20},
            "reconnect": {"after_drop_s": 2, "after_drop_jitter_s": 1},
        }
    )
    sources = [
        Source(
            url=f"http://127.0.0.1:{port}/{m}/c", camera_ids=[f"{mode}-{k}-{m}"], mode=mode, hz=2
        )
        for mode, modes in (("stream", STREAMS), ("snapshot", SNAPSHOTS))
        for k, m in enumerate(modes)
    ]
    live = Supervisor(sources, settings)
    samples: list[float] = []

    async def sample() -> None:
        end = time.monotonic() + minutes * 60
        while (left := end - time.monotonic()) > 0:
            await asyncio.sleep(min(30, left))
            samples.append(await asyncio.to_thread(memory_mb))
            print(f"memory {samples[-1]:.1f} MB  tasks {len(asyncio.all_tasks())}  {live.stats()}")
        os.kill(os.getpid(), signal.SIGTERM)

    start = memory_mb()
    sampler = asyncio.create_task(sample())
    await _until_signal(live)
    await sampler
    for c in live.cameras:
        frame = live.frames.peek(c.source.id)
        print(
            f"{c.source.id:24} pictures {frame.seq if frame else 0:5}  "
            f"failures {c.health.total_failures:4}  up {c.health.availability:.0%}"
        )
    warm = samples[min(3, len(samples) - 1)]  # after 2 minutes everything is allocated
    good = [c for c in live.cameras if c.source.id.endswith("normal")]
    checks = {
        f"memory: start {start:.0f}, after 2 min {warm:.0f}, end {samples[-1]:.0f} MB (max +10 %)":
            samples[-1] <= 1.1 * warm,
        f"connections: at most {live.gate.open_max} of 6": live.gate.open_max <= 6,
        "all connections closed at the end": live.gate.open_now == 0,
        "no task left": len(asyncio.all_tasks()) == 1,
        "good cameras recovered from every outage": all(c.health.availability > 0.7 for c in good),
    }  # fmt: skip
    for text, ok in checks.items():
        print("ok  " if ok else "FAIL", text)
    return all(checks.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--minutes", type=float, default=10)
    minutes = parser.parse_args().minutes
    logging.basicConfig(level=logging.ERROR)
    context = multiprocessing.get_context("spawn")
    ours, theirs = context.Pipe()
    server = context.Process(target=serve, args=(theirs,), daemon=True)
    server.start()
    try:
        return 0 if asyncio.run(soak(ours.recv(), minutes)) else 1
    finally:
        server.terminate()


if __name__ == "__main__":
    sys.exit(main())
