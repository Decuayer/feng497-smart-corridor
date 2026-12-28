"""Latency benchmark of the detector per runtime (one frame at a time, as on the edge).

    _local/venvs/export/bin/python edge/scripts/detection/benchmark.py \
        --weights data/raw/detection/runs/izmir_v1_public/weights/best.pt \
        --out edge/reports/detection/benchmark.json

Runtimes: PyTorch on MPS and CPU, CoreML (mlpackage, compute units ALL), ONNX Runtime with the
CPU and the CoreML execution providers. Each runtime gets --warmup frames, then --frames test
images (real-only split), letterboxed to 640x640 once beforehand so every runtime sees the same
input. Per frame: preprocess, inference and postprocess (NMS) in ms from ultralytics' timers;
reported as p50 and p95. Target: 85 ms per frame end to end (proposal). TensorRT on Jetson is
measured with edge/scripts/detection/trt_benchmark.py on the device (pending hardware).
"""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path

import numpy as np
import yaml

TARGET_MS = 85.0


def bench(model_path: str, device: str, frames: list, warmup: int, providers=None) -> dict:
    from ultralytics import YOLO

    model = YOLO(model_path, task="detect")
    if providers is not None:  # ONNX Runtime: pick the execution provider explicitly
        model.predict(frames[0], imgsz=640, device=device, verbose=False)
        backend = model.predictor.model
        import onnxruntime as ort

        backend.session = ort.InferenceSession(model_path, providers=providers)
        backend.output_names = [o.name for o in backend.session.get_outputs()]
        if hasattr(backend, "io"):  # disable the IO binding of the CPU session
            backend.io = None
    for x in frames[:warmup]:
        model.predict(x, imgsz=640, device=device, verbose=False)
    pre, inf, post = [], [], []
    for x in frames[warmup:]:
        s = model.predict(x, imgsz=640, device=device, verbose=False)[0].speed
        pre.append(s["preprocess"]), inf.append(s["inference"]), post.append(s["postprocess"])
    tot = np.array(pre) + np.array(inf) + np.array(post)
    q = lambda v, p: float(np.percentile(v, p))  # noqa: E731
    return {
        "frames": len(tot),
        "inference_ms": {"p50": q(inf, 50), "p95": q(inf, 95)},
        "total_ms": {"p50": q(tot, 50), "p95": q(tot, 95)},
        "fps_p50": 1000.0 / q(tot, 50),
        "meets_85ms_p95": bool(q(tot, 95) <= TARGET_MS),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--weights", required=True, help=".pt; the .onnx/.mlpackage lie next to it")
    ap.add_argument("--data", default="data/raw/detection/izmir_v1/dataset.yaml")
    ap.add_argument("--frames", type=int, default=300)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    import cv2
    import torch
    from ultralytics.data.augment import LetterBox

    root = Path(yaml.safe_load(open(args.data))["path"])
    paths = sorted((root / "images" / "test").glob("*.jpg"))
    n = args.frames + args.warmup
    paths = (paths * (n // max(len(paths), 1) + 1))[:n]
    box = LetterBox((640, 640), auto=False)
    frames = [box(image=cv2.imread(str(p))) for p in paths]
    w = Path(args.weights)
    runs = {
        "pytorch_mps": (str(w), "mps", None),
        "pytorch_cpu": (str(w), "cpu", None),
        "coreml": (str(w.with_suffix(".mlpackage")), "cpu", None),
        "onnxruntime_cpu": (str(w.with_suffix(".onnx")), "cpu", ["CPUExecutionProvider"]),
        "onnxruntime_coreml_ep": (str(w.with_suffix(".onnx")), "cpu",
                                  ["CoreMLExecutionProvider", "CPUExecutionProvider"]),
    }  # fmt: skip
    out = {"target_ms": TARGET_MS, "machine": {"platform": platform.platform(),
           "processor": platform.processor(), "mps": torch.backends.mps.is_available()},
           "runtimes": {}}  # fmt: skip
    for name, (path, device, prov) in runs.items():
        if name == "pytorch_mps" and not torch.backends.mps.is_available():
            out["runtimes"][name] = {"skipped": "MPS not available"}
            continue
        if not Path(path).exists():
            out["runtimes"][name] = {"skipped": f"{Path(path).name} missing: run export.py"}
            continue
        try:
            out["runtimes"][name] = bench(path, device, frames, args.warmup, prov)
        except Exception as exc:  # report, do not hide: one runtime failing is a result
            out["runtimes"][name] = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        print(name, json.dumps(out["runtimes"][name]))
    out["runtimes"]["tensorrt_fp16_jetson"] = {"pending": "hardware (trt_benchmark.py)"}
    out["runtimes"]["tensorrt_int8_jetson"] = {"pending": "hardware (trt_benchmark.py)"}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1), "utf-8")
    print(f"written {args.out}")


if __name__ == "__main__":
    main()
