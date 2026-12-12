import cv2
import numpy as np
from conftest import make_jpeg

from corridor_edge.stream.frozen import FrozenDetector


def decode(jpeg):
    return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)


def feed(detector, times, jpegs):
    for now, jpeg in zip(times, jpegs, strict=True):
        detector.update(now, jpeg, decode(jpeg))


def test_identical_bytes_freeze_after_the_window():
    d = FrozenDetector(window_s=15)
    feed(d, range(0, 21, 5), [make_jpeg(0, seed=1)] * 5)
    assert not d.is_frozen(14.9)
    assert d.is_frozen(15)


def test_reencoded_picture_counts_as_the_same():
    image = decode(make_jpeg(0, seed=1))
    jpegs = [cv2.imencode(".jpg", image, [1, q])[1].tobytes() for q in (95, 92, 90, 88)]
    d = FrozenDetector(window_s=15, eps=1.0)
    feed(d, (0, 5, 10, 15), jpegs)
    assert len(set(jpegs)) == 4
    assert d.is_frozen(15)


def test_moving_picture_is_not_frozen():
    d = FrozenDetector(window_s=15)
    feed(d, range(0, 50, 10), [make_jpeg(0, seed=i) for i in range(5)])
    assert not d.is_frozen(50)


def test_slow_drift_is_life():
    d = FrozenDetector(window_s=15, eps=5)
    feed(d, range(0, 60, 2), [make_jpeg(40 + 2 * i) for i in range(30)])
    assert not d.is_frozen(60)


def test_no_new_frames_is_frozen():
    d = FrozenDetector(window_s=15)
    feed(d, [0], [make_jpeg(0, seed=1)])
    assert d.is_frozen(20)


def test_nothing_received_is_not_frozen():
    assert not FrozenDetector().is_frozen(1000)


def test_low_resolution_preview_does_not_count_as_motion():
    d = FrozenDetector(window_s=15)
    feed(d, (0, 1, 2), [make_jpeg(0, (120, 68)), make_jpeg(90), make_jpeg(90)])
    assert d.max_diff == 0
    assert d.is_frozen(16)
