import asyncio
import time
from datetime import datetime, timezone

import numpy as np
import pytest

from corridor_edge import paths
from corridor_edge.detect.classes import ClassMap
from corridor_edge.detect.detector import ModelSettings, StubDetector
from corridor_edge.detect.loop import InferenceLoop
from corridor_edge.ingest.slots import LatestFrames


def test_class_map():
    classes = ClassMap.load(paths.CLASS_MAP)
    assert classes.coco["truck"] == "light_commercial"
    assert classes.supports == ["car", "bus", "light_commercial", "motorcycle"]
    counts = classes.counts(["car", "car", "bus"])
    assert counts == {
        "car": 2, "bus": 1, "light_commercial": 0, "motorcycle": 0,
        "ambulance": None, "fire_truck": None,  # cannot be seen: unknown, not zero
    }  # fmt: skip
    with pytest.raises(ValueError, match="unknown project classes"):
        ClassMap(coco={"car": "tank"}, project=["car"])


def test_stub_detector_is_deterministic():
    grey = np.full((100, 200, 3), 200, np.uint8)
    (boxes,) = StubDetector().predict([grey])
    assert [d.cls for d in boxes] == ["car", "car", "car", "bus"]
    assert StubDetector().predict([grey]) == [boxes]


def put(frames, camera_id, value=0, received=None):
    image = np.full((10, 10, 3), value, np.uint8)
    frames.put(camera_id, datetime.now(timezone.utc), received or time.monotonic(), image)


def loop(frames, ids, **model):
    results = []
    settings = ModelSettings(kind="stub", **model)
    detector = StubDetector(settings.stub_delay_s)

    def keep(frame, found, ms):
        results.append((frame, found, ms, time.monotonic() - frame.received))

    runner = InferenceLoop(frames, ids, detector, settings, keep)
    return runner, results


def test_old_pictures_are_skipped_and_the_start_rotates():
    frames = LatestFrames()
    runner, _ = loop(frames, ["a", "b", "c"], max_frame_age_s=1)
    put(frames, "a", received=time.monotonic() - 5)
    put(frames, "b")
    put(frames, "c")
    assert [f.camera_id for f in runner.due()] == ["b", "c"]
    assert runner.stale == 1
    for k in "abc":
        put(frames, k)
    assert [f.camera_id for f in runner.due()] == ["b", "c", "a"]


async def test_slow_detector_means_skipped_pictures_not_growing_delay():
    frames = LatestFrames()
    runner, results = loop(frames, ["a", "b"], stub_delay_s=0.1, batch_size=1)
    task = asyncio.create_task(runner.run())
    end = time.monotonic() + 1.5
    while time.monotonic() < end:  # 100 pictures per second per camera
        put(frames, "a")
        put(frames, "b")
        await asyncio.sleep(0.01)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert frames.overwritten > 200
    assert abs(runner.done["a"] - runner.done["b"]) <= 1  # fair
    assert max(age for *_, age in results[5:]) < 0.25  # one inference plus a poll, not more
    assert runner.stats()["inference_ms_p50"] == pytest.approx(100, abs=30)


async def test_a_failing_result_handler_does_not_stop_the_loop():
    frames = LatestFrames()
    settings = ModelSettings(kind="stub")
    calls = []

    def broken(*result):
        calls.append(result)
        raise RuntimeError("sink bug")

    runner = InferenceLoop(frames, ["a"], StubDetector(), settings, broken)
    task = asyncio.create_task(runner.run())
    for _ in range(3):
        put(frames, "a")
        await asyncio.sleep(0.1)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert len(calls) == 3
