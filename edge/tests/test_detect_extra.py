"""Per-class model choice: a second model may add a class, never touch the counted ones."""

import numpy as np
import pytest

from corridor_edge import paths
from corridor_edge.detect.detector import (
    CombinedDetector,
    Detection,
    ExtraModel,
    ModelSettings,
    StubDetector,
    load_class_map,
    merge,
)

IZMIR = "detection/class_map_izmir_v1.yaml"


def _settings(*classes):
    return ModelSettings(extra=ExtraModel(weights="x.pt", class_map=IZMIR, classes=list(classes)))


def test_the_second_model_adds_ambulance_and_nothing_else():
    main = load_class_map(ModelSettings(), paths.CLASS_MAP)
    both = load_class_map(_settings("ambulance"), paths.CLASS_MAP)
    assert set(both.supports) - set(main.supports) == {"ambulance"}
    assert both.counts([])["ambulance"] == 0 and both.counts([])["fire_truck"] is None


@pytest.mark.parametrize("cls", ["car", "fire_truck"])
def test_it_may_not_take_over_cars_or_claim_an_unsupported_class(cls):
    with pytest.raises(ValueError):
        load_class_map(_settings(cls), paths.CLASS_MAP)


def test_an_ambulance_is_counted_once():
    van = Detection("light_commercial", 0.6, (0, 0, 100, 50))
    car = Detection("car", 0.9, (200, 0, 260, 40))
    amb = Detection("ambulance", 0.7, (2, 0, 101, 50))
    assert merge([van, car], [amb]) == [car, amb]
    assert merge([van, car], []) == [van, car]
    assert merge([], [amb]) == [amb]


def test_other_classes_of_the_second_model_are_ignored():
    bright = np.full((480, 800, 3), 200, np.uint8)  # the stub sees 3 cars and a bus
    one = StubDetector().predict([bright])
    assert CombinedDetector(StubDetector(), StubDetector(), ["ambulance"]).predict([bright]) == one


def test_counting_uses_the_stock_model_by_default():
    from corridor_edge.ingest.config import LiveSettings

    model = LiveSettings.load(paths.EDGE / "configs" / "live.yaml", {}).model
    assert model.weights == "yolov8n.pt" and model.class_map is None and model.extra is None


def test_an_ambulance_also_labelled_as_a_van_is_one_vehicle():
    import importlib.util

    path = paths.EDGE / "scripts" / "detection" / "evaluate.py"
    spec = importlib.util.spec_from_file_location("det_evaluate", path)
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    box = [0, 0, 100, 50]
    c, b = np.array([2, 4, 0]), np.array([box, box, [300, 0, 350, 40]], float)
    assert ev.one_label(c, b)[0].tolist() == [4, 0]  # the van label goes, the other car stays
    assert ev.one_label(c[[0, 2]], b[[0, 2]])[0].tolist() == [2, 0]  # no ambulance: unchanged
