import asyncio
import json
import socket
import time
from datetime import datetime, timezone

import cv2
import httpx
import numpy as np
import pytest
from test_pipeline import settings
from test_roi import roi

from corridor_edge import paths
from corridor_edge.cameras.registry import load_registry
from corridor_edge.detect.classes import ClassMap
from corridor_edge.detect.detector import make_detector
from corridor_edge.ingest.config import Source
from corridor_edge.ingest.slots import LatestFrames
from corridor_edge.ingest.supervisor import Supervisor
from corridor_edge.pipeline import Pipeline
from corridor_edge.preview.server import Preview, PreviewSettings, mosaic
from corridor_edge.record.recorder import NoBlur, PlateFaceBlur, Recorder, make_anonymizer
from corridor_edge.roi.models import Lane
from corridor_edge.telemetry.sinks import Sinks


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def test_preview_shows_mosaic_health_and_lanes(server):
    live = settings()
    live.preview.port = free_port()
    live.gate.max_connections = 2  # two permanent streams
    classes = ClassMap.load(paths.CLASS_MAP)
    sources = [Source(url=server.url("normal", c), camera_ids=[c], mode="stream", hz=5)
               for c in ("tekel-meydani", "2-kordon")]  # fmt: skip
    west = Lane(id="west_1", approach="west", polygon=[(0, 100), (150, 100), (150, 200), (0, 200)])
    lanes = roi().model_copy(update={"image_size": (320, 240), "lanes": [west]})
    pipeline = Pipeline(sources, live, load_registry(paths.REGISTRY), classes,
                        make_detector(live.model, classes, paths.MODELS), Sinks([]),
                        rois={"tekel-meydani": lanes})  # fmt: skip
    preview = Preview(pipeline, live.preview)
    await preview.start()
    stop = asyncio.Event()
    task = asyncio.create_task(pipeline.run(stop))
    try:
        assert preview.server.sockets[0].getsockname()[0] == "127.0.0.1"
        await asyncio.sleep(1.2)
        base = f"http://127.0.0.1:{preview.port}"
        async with httpx.AsyncClient() as client:
            page = await client.get(base + "/")
            health = (await client.get(base + "/health")).json()
            picture = await client.get(base + "/mosaic.jpg")
            missing = await client.get(base + "/nope")
            post = await client.post(base + "/health")
    finally:
        stop.set()
        await task
        await preview.stop()
    assert page.status_code == 200 and "tekel-meydani" in page.text and "west_1:" in page.text
    states = {c["camera_id"]: c for c in health["cameras"]}
    assert states["tekel-meydani"]["state"] == "ONLINE" and states["2-kordon"]["analysed"] > 0
    assert states["tekel-meydani"]["lanes"].startswith("west_1:")
    image = cv2.imdecode(np.frombuffer(picture.content, np.uint8), cv2.IMREAD_COLOR)
    assert picture.headers["content-type"] == "image/jpeg" and image.shape == (300, 960, 3)
    assert (missing.status_code, post.status_code) == (404, 405)


def test_empty_mosaic():
    assert mosaic([], 320).shape == (200, 320, 3)


def test_preview_port_is_never_privileged_or_tensorboard_by_default():
    assert PreviewSettings().port == 8090
    with pytest.raises(ValueError):
        PreviewSettings(port=80)


def put(frames, camera_id="tekel-meydani"):
    image = np.random.default_rng().integers(0, 255, (48, 64, 3), np.uint8)
    return frames.put(camera_id, datetime.now(timezone.utc), time.monotonic(), image)


def source(camera_id="tekel-meydani"):
    return Source(url="http://x", camera_ids=[camera_id], mode="stream", hz=2)


async def test_recorder_rate_files_and_metadata(tmp_path):
    frames = LatestFrames()
    recorder = Recorder(frames, [source(), source("2-kordon")], tmp_path, every_s=0.4)
    task = asyncio.create_task(recorder.run())
    end = time.monotonic() + 1.3
    while time.monotonic() < end:
        put(frames)
        await asyncio.sleep(0.05)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    jpgs = sorted(tmp_path.glob("tekel-meydani/*/*.jpg"))
    assert 3 <= len(jpgs) <= 4  # every 0.4 s, not every picture
    assert not list(tmp_path.glob("2-kordon/*/*.jpg"))  # no picture, nothing saved
    (meta_file,) = tmp_path.glob("metadata_*.jsonl")
    meta = [json.loads(line) for line in meta_file.read_text().splitlines()]
    assert [m["file"] for m in meta] == [p.relative_to(tmp_path).as_posix() for p in jpgs]
    assert meta[0]["blur"] == "none" and meta[0]["source"] == "live_izum"
    assert (meta[0]["width"], meta[0]["height"]) == (64, 48)


def test_recorder_never_saves_the_same_picture_twice(tmp_path):
    frames = LatestFrames()
    recorder = Recorder(frames, [source()], tmp_path, every_s=0)
    put(frames)
    assert len(recorder.due(time.monotonic())) == 1
    recorder._saved_seq["tekel-meydani"] = frames.peek("tekel-meydani").seq
    assert recorder.due(time.monotonic()) == []


def test_blur_hook_refuses_until_implemented():
    assert isinstance(make_anonymizer(False), NoBlur)
    with pytest.raises(NotImplementedError, match="interface only"):
        PlateFaceBlur()


async def test_recording_from_the_fake_server(server, tmp_path):
    supervisor = Supervisor(
        [source().model_copy(update={"url": server.url("normal", "a")})], settings()
    )
    sources = [supervisor.cameras[0].source]
    recorder = Recorder(supervisor.frames, sources, tmp_path, every_s=0.3)
    stop = asyncio.Event()
    asyncio.get_running_loop().call_later(1.2, stop.set)
    task = asyncio.create_task(recorder.run())
    await supervisor.run(stop)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert 3 <= recorder.saved <= 5
    assert cv2.imread(str(next(tmp_path.glob("tekel-meydani/*/*.jpg")))).shape == (240, 320, 3)
