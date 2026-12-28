"""Export the detector to ONNX and CoreML and check that ONNX gives the same detections.

    _local/venvs/export/bin/python edge/scripts/detection/export.py \
        --weights data/raw/detection/runs/izmir_v1_public/weights/best.pt \
        --out edge/reports/detection/export.json

ONNX: opset 17 (pinned), 640x640, batch 1, no dynamic axes, simplified. CoreML: mlpackage,
640x640, no embedded NMS (the same post-processing as the other runtimes). Exported files land
next to the weights (data/, gitignored); only their sha256 goes into the report.

Parity: on --parity-images test images (real-only split), letterboxed to the same 640x640 input
(PyTorch would otherwise pad to a smaller rectangle), the ONNX Runtime (CPU) detections at
conf 0.25 are matched to the PyTorch ones (same class, IoU >= 0.9). Pass if >= 99 % of the boxes
match and the confidence differs by at most 0.01 on average.

ASSUMPTION: the export runs in a separate Python 3.12 venv (coremltools has no native build for
Python 3.14); see edge/docs/HANDOFF_detection.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from pathlib import Path

import numpy as np
import yaml

OPSET = 17
IMGSZ = 640


def sha(path: Path) -> str:
    h = hashlib.sha256()
    if path.is_dir():  # mlpackage: hash every file in a stable order
        for f in sorted(p for p in path.rglob("*") if p.is_file()):
            h.update(f.relative_to(path).as_posix().encode())
            h.update(f.read_bytes())
    else:
        h.update(path.read_bytes())
    return h.hexdigest()


def _iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    tl = np.maximum(a[:, None, :2], b[None, :, :2])
    br = np.minimum(a[:, None, 2:], b[None, :, 2:])
    inter = np.prod(np.clip(br - tl, 0, None), axis=2)
    area = lambda x: np.prod(x[:, 2:] - x[:, :2], axis=1)  # noqa: E731
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


def parity(pt: str, onnx: str, images: list[Path]) -> dict:
    from ultralytics import YOLO

    a, b = YOLO(pt), YOLO(onnx, task="detect")
    n = matched = 0
    dconf: list[float] = []
    import cv2
    from ultralytics.data.augment import LetterBox

    box = LetterBox((IMGSZ, IMGSZ), auto=False)  # identical 640x640 input for both runtimes
    for img in images:
        x = box(image=cv2.imread(str(img)))
        ra = a.predict(x, imgsz=IMGSZ, conf=0.25, device="cpu", verbose=False)[0].boxes
        rb = b.predict(x, imgsz=IMGSZ, conf=0.25, device="cpu", verbose=False)[0].boxes
        ba, bb = ra.xyxy.numpy(), rb.xyxy.numpy()
        n += len(ba)
        if not len(ba) or not len(bb):
            continue
        iou = _iou(ba, bb) * (ra.cls.numpy()[:, None] == rb.cls.numpy()[None, :])
        for i in range(len(ba)):
            j = int(iou[i].argmax())
            if iou[i, j] >= 0.9:
                matched += 1
                dconf.append(abs(float(ra.conf[i]) - float(rb.conf[j])))
    share = matched / n if n else 1.0
    mean_dconf = float(np.mean(dconf)) if dconf else 0.0
    return {"images": len(images), "boxes_pytorch": n, "matched_share": share,
            "mean_abs_conf_diff": mean_dconf,
            "pass": bool(share >= 0.99 and mean_dconf <= 0.01)}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--weights", required=True)
    ap.add_argument("--data", default="data/raw/detection/izmir_v1/dataset.yaml")
    ap.add_argument("--parity-images", type=int, default=100)
    ap.add_argument("--skip-coreml", action="store_true")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    import coremltools
    import onnx
    import onnxruntime
    import torch
    import ultralytics
    from ultralytics import YOLO

    weights = Path(args.weights)
    report = {"weights_sha256": sha(weights), "imgsz": IMGSZ,
              "versions": {"python": platform.python_version(), "torch": torch.__version__,
                           "ultralytics": ultralytics.__version__, "onnx": onnx.__version__,
                           "onnxruntime": onnxruntime.__version__,
                           "coremltools": coremltools.__version__}}  # fmt: skip
    onnx_path = Path(YOLO(str(weights)).export(format="onnx", imgsz=IMGSZ, opset=OPSET,
                                                dynamic=False, simplify=True, batch=1))  # fmt: skip
    m = onnx.load(str(onnx_path))
    report["onnx"] = {"sha256": sha(onnx_path), "opset": OPSET,
                      "input": [d.dim_value for d in
                                m.graph.input[0].type.tensor_type.shape.dim]}  # fmt: skip
    if not args.skip_coreml:
        ml = Path(YOLO(str(weights)).export(format="coreml", imgsz=IMGSZ, nms=False, batch=1))
        report["coreml"] = {"sha256": sha(ml), "format": ml.suffix}
    root = Path(yaml.safe_load(open(args.data))["path"])
    images = sorted((root / "images" / "test").glob("*.jpg"))[: args.parity_images]
    report["parity_onnx"] = parity(str(weights), str(onnx_path), images)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1), "utf-8")
    print(json.dumps(report["parity_onnx"]))
    print(f"written {args.out}")


if __name__ == "__main__":
    main()
