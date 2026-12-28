"""Runtime selection of the detector (PyTorch / ONNX / CoreML / TensorRT), mocked: no model,
no GPU and no ultralytics needed."""

import sys
import types

import numpy as np
import pytest

from corridor_edge import paths
from corridor_edge.detect import detector as D
from corridor_edge.detect.classes import ClassMap


def test_runtime_files_and_devices():
    w = paths.MODELS / "izmir_v1.pt"
    assert D.runtime_weights(w, "onnx").name == "izmir_v1.onnx"
    assert D.runtime_weights(w, "coreml").name == "izmir_v1.mlpackage"
    assert D.runtime_weights(w, "tensorrt").name == "izmir_v1.engine"
    assert D.runtime_device("tensorrt", "auto") == "cuda"
    assert D.runtime_device("onnx", "mps") == "cpu"
    with pytest.raises(ValueError, match="cuda"):
        D.runtime_device("tensorrt", "mps")


def test_finetuned_class_map_follows_the_recall_rule():
    m = D.load_class_map(D.ModelSettings(class_map="detection/class_map_izmir_v1.yaml"),
                         paths.CLASS_MAP)  # fmt: skip
    assert "ambulance" in m.supports and "fire_truck" not in m.supports
    assert m.counts([])["fire_truck"] is None
    assert (
        D.load_class_map(D.ModelSettings(), paths.CLASS_MAP).supports
        == ClassMap.load(paths.CLASS_MAP).supports
    )


@pytest.fixture()
def fake_ultralytics(monkeypatch):
    made = []

    class Boxes:
        def __init__(self):
            def t(a):
                return types.SimpleNamespace(cpu=lambda: types.SimpleNamespace(numpy=lambda: a))

            self.cls, self.conf = t(np.array([4.0])), t(np.array([0.9]))
            self.xyxy = t(np.array([[1.0, 2.0, 3.0, 4.0]]))

    class YOLO:
        names = {0: "car", 1: "bus", 2: "light_commercial", 3: "motorcycle", 4: "ambulance",
                 5: "fire_truck"}  # fmt: skip

        def __init__(self, path, task=None):
            made.append((path, task))

        def predict(self, images, **kw):
            made.append(kw)
            return [types.SimpleNamespace(boxes=Boxes()) for _ in images]

    no = types.SimpleNamespace(is_available=lambda: False)
    torch = types.SimpleNamespace(
        set_num_threads=lambda n: None, cuda=no, backends=types.SimpleNamespace(mps=no)
    )
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=YOLO))
    return made


@pytest.mark.parametrize("runtime,suffix,device", [("onnx", ".onnx", "cpu"),
                                                   ("tensorrt", ".engine", "cuda")])  # fmt: skip
def test_exported_runtime_is_loaded(tmp_path, fake_ultralytics, runtime, suffix, device):
    (tmp_path / f"izmir_v1{suffix}").write_bytes(b"model")
    s = D.ModelSettings(weights=str(tmp_path / "izmir_v1.pt"), runtime=runtime,
                        class_map="detection/class_map_izmir_v1.yaml")  # fmt: skip
    det = D.YoloDetector(s, D.load_class_map(s, paths.CLASS_MAP), tmp_path)
    assert fake_ultralytics[0] == (str(tmp_path / f"izmir_v1{suffix}"), "detect")
    assert det.device == device and det.name == f"izmir_v1{suffix}"
    (boxes,) = det.predict([np.zeros((8, 8, 3), np.uint8)])
    assert boxes[0].cls == "ambulance"
    assert 5 not in fake_ultralytics[-1]["classes"]  # fire_truck is not asked for


def test_missing_export_is_a_clear_error(tmp_path, fake_ultralytics):
    s = D.ModelSettings(weights=str(tmp_path / "izmir_v1.pt"), runtime="coreml")
    with pytest.raises(RuntimeError, match="export"):
        D.YoloDetector(s, ClassMap.load(paths.CLASS_MAP), tmp_path)
