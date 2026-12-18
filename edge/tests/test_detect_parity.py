"""ONNX export parity (Phase 2b). Runs only where the fine-tuned weights, their ONNX export and
onnxruntime exist (local, gitignored data); otherwise skipped, never faked."""

from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[2]
WEIGHTS = REPO / "data/raw/detection/runs/izmir_v1_public/weights/best.pt"
TEST_IMAGES = REPO / "data/raw/detection/izmir_v1/images/test"


HAVE_FILES = WEIGHTS.with_suffix(".onnx").exists() and TEST_IMAGES.exists()


@pytest.mark.skipif(not HAVE_FILES, reason="needs the local izmir_v1 weights, ONNX and test set")
def test_onnx_gives_the_pytorch_detections():
    pytest.importorskip("onnxruntime")
    ultralytics = pytest.importorskip("ultralytics")
    import cv2
    from ultralytics.data.augment import LetterBox

    pt, onnx = ultralytics.YOLO(str(WEIGHTS)), ultralytics.YOLO(str(WEIGHTS.with_suffix(".onnx")),
                                                                task="detect")  # fmt: skip
    box = LetterBox((640, 640), auto=False)
    n = matched = 0
    for img in sorted(TEST_IMAGES.glob("*.jpg"))[:20]:
        x = box(image=cv2.imread(str(img)))
        a = pt.predict(x, imgsz=640, conf=0.25, device="cpu", verbose=False)[0].boxes
        b = onnx.predict(x, imgsz=640, conf=0.25, device="cpu", verbose=False)[0].boxes
        n += len(a)
        for cls, xyxy in zip(a.cls.numpy(), a.xyxy.numpy(), strict=True):
            same = b.cls.numpy() == cls
            if same.any() and np.abs(b.xyxy.numpy()[same] - xyxy).max(axis=1).min() < 2.0:
                matched += 1
    assert n > 0 and matched / n >= 0.99
