#!/usr/bin/env python3
# ruff: noqa: E501  (a test script: long check labels read better on one line)
"""Offline soak test of the whole live pipeline against the fake camera server. No real camera.

    .venv/bin/python scripts/soak_offline.py --minutes 60 [--out DIR] [--yolo] [--tracemalloc]

Ingestion, inference (stub detector, or real YOLOv8n with --yolo), ROI lanes, schema-checked
telemetry to JSONL and to a private Mosquitto (if installed), the preview and the recorder,
all at once. The fake server runs in its own process, so memory figures are the pipeline's.
Forced outages: the whole server goes down for 10 s every 2 minutes, one stream closes after
5 pictures every time, one is frozen. The run ends with SIGTERM, like a real one.
Exit code 1 = a check failed.

The length is wall-clock time (on macOS the monotonic clock stops while the machine sleeps).
Progress goes to stdout and to OUT/soak.log; each line says how long the machine slept so far.
Runs of 30 minutes or more start `caffeinate -i` (macOS) for their own lifetime; it prevents
idle sleep, not sleep from closing the lid on battery. Shutting down may take 60 s at most,
then the stacks go to soak.log and the exit code is 1.
"""

import argparse
import asyncio
import gc
import json
import logging
import multiprocessing
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from conftest import make_jpeg  # noqa: E402
from fake_mjpeg import FakeMjpegServer  # noqa: E402

from corridor_edge import paths  # noqa: E402
from corridor_edge.cameras.registry import load_registry  # noqa: E402
from corridor_edge.cli import _until_signal  # noqa: E402
from corridor_edge.detect.classes import ClassMap  # noqa: E402
from corridor_edge.detect.detector import make_detector  # noqa: E402
from corridor_edge.ingest.config import LiveSettings, Source  # noqa: E402
from corridor_edge.pipeline import Pipeline  # noqa: E402
from corridor_edge.record.recorder import Recorder  # noqa: E402
from corridor_edge.roi.models import Lane, Roi  # noqa: E402
from corridor_edge.telemetry.messages import validate  # noqa: E402
from corridor_edge.telemetry.sinks import JsonlSink, MqttSettings, MqttSink, Sinks  # noqa: E402

# Real registry ids, so the telemetry carries real mappings. (camera id, fake server mode)
STREAMS = [("tekel-meydani", "normal"), ("alsancak-gar", "normal"),
           ("2-kordon", "drop_after_n"), ("kahramanlar-kapisi", "frozen")]  # fmt: skip
SNAPSHOTS = [("konak-dis-hastanesi", "normal"), ("murselpasa-bulvari", "normal"),
             ("tepecik-kavsagi", "garbage"), ("ikicesmelik", "http_500"),
             ("basmane-kavsagi", "stall")]  # fmt: skip
GOOD = ["tekel-meydani", "alsancak-gar", "konak-dis-hastanesi", "murselpasa-bulvari"]
LOG: list = []  # the open soak.log, once main() has opened it


def say(text: str) -> None:
    print(text, flush=True)
    for log in LOG:
        log.write(text + "\n")
        log.flush()


def serve(pipe) -> None:
    async def main() -> None:
        fake = FakeMjpegServer(
            make_jpeg(0, (240, 135)), [make_jpeg(0, (800, 480), seed=i) for i in range(40)], 0.08
        )
        await fake.start()
        pipe.send(fake.port)
        while True:
            await asyncio.sleep(110)
            fake.down = True
            await asyncio.sleep(10)
            fake.down = False

    asyncio.run(main())


def memory_mb() -> float:
    """macOS: the footprint (RSS shrinks when memory gets compressed). Elsewhere: RSS."""
    if sys.platform == "darwin":
        out = subprocess.run(["footprint", str(os.getpid())], capture_output=True, text=True)
        value, unit = re.search(r"Footprint: ([\d.]+) (KB|MB|GB)", out.stdout).groups()
        return float(value) * {"KB": 1 / 1024, "MB": 1, "GB": 1024}[unit]
    out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True)
    return int(out.stdout) / 1024


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_broker(directory: Path) -> tuple[subprocess.Popen | None, int]:
    binary = shutil.which("mosquitto") or shutil.which("/opt/homebrew/sbin/mosquitto")
    port = free_port()
    if not binary:
        return None, port
    conf = directory / "mosquitto.conf"
    conf.write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n")
    return subprocess.Popen([binary, "-c", str(conf)], stderr=subprocess.DEVNULL), port


async def soak(
    fake_port: int, minutes: float, out: Path, yolo: bool, broker_port: int, trace: bool = False
) -> bool:
    settings = LiveSettings.model_validate(
        {
            "gate": {"max_connections": 6, "connect_gap_s": 0,
                     "stop_cameras": 10**9, "stop_same_camera": 10**9},  # outages repeat here
            "freeze": {"window_s": 5},
            "health": {"backoff_cap_s": 10, "circuit_retry_s": 20},
            # Shorter than the real 60 s: otherwise the good cameras would mostly wait.
            "reconnect": {"after_drop_s": 2, "after_drop_jitter_s": 1},
            "model": {"kind": "yolo" if yolo else "stub", "device": "cpu", "batch_size": 4},
            "preview": {"port": free_port()},
            "synthetic": True,  # fake server: never claim live IZUM pictures
        }
    )  # fmt: skip
    sources = [
        Source(url=f"http://127.0.0.1:{fake_port}/{mode}/{cid}", camera_ids=[cid], mode=kind,
               hz=2 if kind == "stream" else 0.5)
        for kind, cams in (("stream", STREAMS), ("snapshot", SNAPSHOTS))
        for cid, mode in cams
    ]  # fmt: skip
    roi = Roi(camera_id="tekel-meydani", image_size=(800, 480), drawn_on="synthetic",
              drawn_by="soak", drawn_at="2026-12-12",
              lanes=[Lane(id="west_1", approach="west", polygon=[(0, 0), (400, 0), (400, 480), (0, 480)]),
                     Lane(id="west_2", approach="west", polygon=[(400, 0), (800, 0), (800, 480), (400, 480)])])  # fmt: skip
    classes = ClassMap.load(paths.CLASS_MAP)
    jsonl = JsonlSink(out / "telemetry")
    mqtt = MqttSink(MqttSettings(port=broker_port))
    pipeline = Pipeline(sources, settings, load_registry(paths.REGISTRY), classes,
                        make_detector(settings.model, classes, paths.MODELS), Sinks([jsonl, mqtt]),
                        rois={"tekel-meydani": roi}, drop_log=out / "drops.jsonl")  # fmt: skip
    recorder = Recorder(pipeline.supervisor.frames, sources[:2], out / "frames", every_s=30)
    samples: list[tuple[float, float, int]] = []
    seen_at: dict[str, float] = {}
    preview_ok: list[bool] = []
    heap: list[tuple[float, float, float]] = []  # minute, heap MB after gc, before; --tracemalloc
    baseline: list[tracemalloc.Snapshot] = []

    async def sample() -> None:
        started, started_mono = time.time(), time.monotonic()
        end = started + minutes * 60
        async with httpx.AsyncClient() as client:
            while (left := end - time.time()) > 0:
                await asyncio.sleep(min(60, left))
                try:
                    health = (
                        await client.get(f"http://127.0.0.1:{settings.preview.port}/health")
                    ).json()
                    preview_ok.append(True)
                except httpx.HTTPError:
                    preview_ok.append(False)
                    health = {"analysed": None}
                mem = await asyncio.to_thread(memory_mb)
                if trace:
                    minute = (time.time() - started) / 60
                    raw = tracemalloc.get_traced_memory()[0] / 2**20
                    gc.collect()  # what is left after a full collection is what really stays
                    heap.append((minute, tracemalloc.get_traced_memory()[0] / 2**20, raw))
                    if minute >= 5 and not baseline:
                        baseline.append(tracemalloc.take_snapshot())
                samples.append(((time.time() - started) / 60, mem, health["analysed"]))
                slept = max(0.0, (time.time() - started) - (time.monotonic() - started_mono))
                say(f"{time.strftime('%H:%M:%S')} {samples[-1][0]:5.1f} min  slept {slept:5.0f} s  memory {mem:6.1f} MB  analysed {health['analysed']}  "
                      f"tasks {len(asyncio.all_tasks())}  mqtt {mqtt.published}/{mqtt.dropped}"
                      + (f"  heap {heap[-1][2]:.1f} MB, after gc {heap[-1][1]:.1f}" if trace else ""))  # fmt: skip
        if baseline:
            growth = tracemalloc.take_snapshot().compare_to(baseline[0], "lineno")
            say("biggest heap growth since minute 5:")
            for stat in growth[:12]:
                say(f"  {stat.size_diff / 1024:+9.1f} KiB  {stat.count_diff:+7d}  {stat.traceback}")
        os.kill(os.getpid(), signal.SIGTERM)

    original = pipeline._result

    def note(frame, detections, ms):
        seen_at[frame.camera_id] = time.monotonic()
        original(frame, detections, ms)

    pipeline.inference.on_result = note
    start_mem = memory_mb()

    class Everything:
        """The pipeline plus the recorder; the preview reads the pipeline through it."""

        def __getattr__(self, name):
            return getattr(pipeline, name)

        async def run(self, stop):
            task = asyncio.create_task(recorder.run())
            try:
                await pipeline.run(stop)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    sampler = asyncio.create_task(sample())
    ended = time.monotonic()
    await _until_signal(Everything(), preview=True, dump_to=LOG[0] if LOG else None)
    ended = time.monotonic()
    await sampler
    await asyncio.sleep(0.2)
    summary = pipeline.summary()
    lines = [json.loads(x) for f in (out / "telemetry").glob("*.jsonl") for x in f.open()]
    invalid = 0
    for message in lines:
        try:
            validate(message)
        except ValueError:
            invalid += 1
    try:
        socket.create_connection(("127.0.0.1", settings.preview.port), 0.5).close()
        preview_closed = False
    except OSError:
        preview_closed = True
    drops = (out / "drops.jsonl").read_text().splitlines() if (out / "drops.jsonl").exists() else []
    warm = next((m for t, m, _ in samples if t >= 10), samples[-1][1])
    end_mem = samples[-1][1]
    lanes_seen = any(m["payload"]["lanes"] for m in lines if m["type"] == "camera_observation")
    checks = {
        f"memory: start {start_mem:.0f}, at 10 min {warm:.0f}, end {end_mem:.0f}, "
        f"max {max(m for _, m, _ in samples):.0f} MB (end <= 10 min + 15 %)": end_mem <= 1.15 * warm,
        f"good cameras analysed in the last 3 min: {sorted(c for c in GOOD if ended - seen_at.get(c, 0) < 180)}":
            all(ended - seen_at.get(c, 0) < 180 for c in GOOD),
        "good cameras up > 70 %: " + ", ".join(
            f"{c.source.id} {c.health.availability:.0%}" for c in pipeline.supervisor.cameras
            if c.source.id in GOOD): all(c.health.availability > 0.7 for c in pipeline.supervisor.cameras
                                          if c.source.id in GOOD),
        f"telemetry: {len(lines)} JSONL messages, {invalid} invalid, lanes present": invalid == 0
            and lanes_seen and summary["invalid_messages"] == 0 and summary["sink_failures"] == 0,
        f"mqtt: {mqtt.published} published, {mqtt.dropped} dropped": mqtt.published > 0
            or broker_port == 0,
        f"preview answered {sum(preview_ok)}/{len(preview_ok)} times, closed at the end":
            all(preview_ok) and preview_closed,
        f"recorder saved {recorder.saved} pictures": recorder.saved >= minutes * 2 * 0.8,
        f"drops logged: {len(drops)}": len(drops) > 0,
        f"connections at the end: {pipeline.supervisor.gate.open_now}": pipeline.supervisor.gate.open_now == 0,
        "no task left": len(asyncio.all_tasks()) == 1,
    }  # fmt: skip
    if heap:
        warm_heap = next((m for t, m, _ in heap if t >= 10), heap[-1][1])
        checks[
            f"python heap after gc: at 10 min {warm_heap:.1f}, end {heap[-1][1]:.1f} MB (end <= 10 min + 2 MB)"
        ] = (heap[-1][1] <= warm_heap + 2)
    report = {"minutes": minutes, "samples": samples, "heap_mb": heap, "summary": summary,
              "checks": {k: bool(v) for k, v in checks.items()}}  # fmt: skip
    (out / "soak_report.json").write_text(json.dumps(report, indent=2, default=str))
    say(json.dumps({k: summary[k] for k in ("analysed", "inference_ms_p50", "inference_ms_p95",
                                                "stale_dropped", "ingest_overwritten")}))  # fmt: skip
    for text, ok in checks.items():
        say(("ok   " if ok else "FAIL ") + text)
    say(f"report: {out / 'soak_report.json'}")
    return all(checks.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--minutes", type=float, default=60)
    parser.add_argument("--out", type=Path, default=None, help="default: a new temporary folder")
    parser.add_argument("--yolo", action="store_true", help="real YOLOv8n on the CPU")
    parser.add_argument("--tracemalloc", action="store_true",
                        help="trace the Python heap; prints where it grew since minute 5")  # fmt: skip
    args = parser.parse_args()
    out = args.out or Path(tempfile.mkdtemp(prefix="edge-soak-"))
    out.mkdir(parents=True, exist_ok=True)
    LOG.append((out / "soak.log").open("a"))
    logging.basicConfig(level=logging.ERROR, stream=LOG[0])
    say(f"{time.strftime('%Y-%m-%d %H:%M:%S')} soak {args.minutes:g} min, out {out}")
    awake = None
    if sys.platform == "darwin" and args.minutes >= 30 and shutil.which("caffeinate"):
        awake = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    broker, broker_port = start_broker(out)
    context = multiprocessing.get_context("spawn")
    ours, theirs = context.Pipe()
    server = context.Process(target=serve, args=(theirs,), daemon=True)
    server.start()
    if args.tracemalloc:
        tracemalloc.start()
    try:
        port = ours.recv()
        ok = asyncio.run(
            soak(port, args.minutes, out, args.yolo, broker_port if broker else 0, args.tracemalloc)
        )
        return 0 if ok else 1
    finally:
        server.terminate()
        if awake:
            awake.terminate()
        if broker:
            broker.terminate()
            broker.wait(5)


if __name__ == "__main__":
    sys.exit(main())
