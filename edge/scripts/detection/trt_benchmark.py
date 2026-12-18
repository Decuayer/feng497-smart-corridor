"""Latency of a TensorRT engine ON THE JETSON (pending hardware): p50/p95 per frame against the
85 ms target, the same protocol as benchmark.py (letterboxed 640x640 test images, warm-up).

    python edge/scripts/detection/trt_benchmark.py --engine <best_fp16.engine> \
        --out edge/reports/detection/benchmark_jetson_fp16.json
"""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path

import yaml


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--engine", required=True)
    ap.add_argument("--data", default="data/raw/detection/izmir_v1/dataset.yaml")
    ap.add_argument("--frames", type=int, default=300)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    import cv2
    from benchmark import TARGET_MS, bench  # same directory
    from ultralytics.data.augment import LetterBox

    root = Path(yaml.safe_load(open(args.data))["path"])
    paths = sorted((root / "images" / "test").glob("*.jpg"))
    n = args.frames + args.warmup
    paths = (paths * (n // max(len(paths), 1) + 1))[:n]
    box = LetterBox((640, 640), auto=False)
    frames = [box(image=cv2.imread(str(p))) for p in paths]
    res = bench(args.engine, "cuda", frames, args.warmup)
    out = {"target_ms": TARGET_MS, "machine": platform.platform(), "engine": Path(args.engine).name,
           "result": res}  # fmt: skip
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1), "utf-8")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
