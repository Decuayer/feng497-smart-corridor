import cv2
import numpy as np
import pytest

from corridor_edge.detect.weather import CONDITIONS, apply


def picture() -> np.ndarray:
    img = np.full((240, 320, 3), 90, np.uint8)
    cv2.rectangle(img, (100, 80), (220, 180), (220, 220, 220), -1)
    return img


def contrast(img: np.ndarray) -> float:
    return float(img[130, 160].mean()) - float(img[20:60, 20:60].mean())


@pytest.mark.parametrize("name", CONDITIONS)
def test_same_seed_same_picture_and_same_size(name):
    a, b = apply(picture(), name, 3), apply(picture(), name, 3)
    assert a.shape == picture().shape and a.dtype == np.uint8
    assert np.array_equal(a, b)


def test_every_condition_costs_light_or_contrast():
    clear = picture()
    assert apply(clear, "night").mean() < 0.6 * clear.mean()
    assert apply(clear, "night_heavy").mean() < apply(clear, "night").mean()
    for kind in ("rain", "fog"):
        assert contrast(apply(clear, f"{kind}_heavy")) < contrast(apply(clear, kind))
        assert contrast(apply(clear, kind)) < contrast(clear)


def test_unknown_condition():
    with pytest.raises(ValueError, match="snow"):
        apply(picture(), "snow")
