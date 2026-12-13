import os

import cv2
import numpy as np
import pytest
from fake_mjpeg import FakeMjpegServer


def pytest_addoption(parser):
    parser.addoption("--run-live", action="store_true", help="contact the real IZUM cameras")


def pytest_collection_modifyitems(config, items):
    # Not a default `-m "not live"`: CI passes its own -m, which would replace it.
    if config.getoption("--run-live") or os.environ.get("EDGE_RUN_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="needs --run-live or EDGE_RUN_LIVE=1")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


def make_jpeg(value: int, size: tuple[int, int] = (320, 240), seed: int | None = None) -> bytes:
    width, height = size
    image = np.full((height, width, 3), value, np.uint8)
    if seed is not None:
        noise = np.random.default_rng(seed).integers(0, 256, (6, 8, 3), np.uint8)
        image = cv2.resize(noise, size, interpolation=cv2.INTER_NEAREST)
    return cv2.imencode(".jpg", image)[1].tobytes()


@pytest.fixture
async def server():
    fake = FakeMjpegServer(
        preview=make_jpeg(0, (120, 68)), frames=[make_jpeg(0, seed=i) for i in range(50)]
    )
    await fake.start()
    yield fake
    await fake.stop()
