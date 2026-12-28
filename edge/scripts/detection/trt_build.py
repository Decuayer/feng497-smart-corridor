"""Build TensorRT engines (FP16 and INT8) of the detector ON THE JETSON. Pending hardware:
not run yet, no result exists.

    python edge/scripts/detection/trt_build.py --weights <best.pt> --precision fp16
    python edge/scripts/detection/trt_build.py --weights <best.pt> --precision int8 \
        --calib-dir data/raw/detection/tekel_calib --calib-images 500

INT8 calibration uses daylight Tekel frames from --calib-dir (local, gitignored; never commit
frames). The script writes a temporary dataset YAML that points ultralytics' calibrator at them.
Output: <stem>_<precision>.engine next to the weights, and a JSON line with its sha256.
Then: edge/scripts/detection/trt_benchmark.py, and model.runtime: tensorrt in the edge config.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import yaml

NAMES = ["car", "bus", "light_commercial", "motorcycle", "ambulance", "fire_truck"]


def calib_yaml(calib_dir: Path, limit: int, tmp: Path) -> Path:
    images = sorted(p for p in calib_dir.rglob("*") if p.suffix.lower() in (".jpg", ".png"))
    if len(images) < 100:
        raise SystemExit(f"{calib_dir}: {len(images)} images, need >= 100 for INT8 calibration")
    lst = tmp / "calib.txt"
    lst.write_text("\n".join(str(p.resolve()) for p in images[:limit]) + "\n")
    data = tmp / "calib.yaml"
    data.write_text(yaml.safe_dump({"path": str(tmp), "train": str(lst), "val": str(lst),
                                    "names": dict(enumerate(NAMES))}))  # fmt: skip
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--weights", required=True)
    ap.add_argument("--precision", choices=("fp16", "int8"), required=True)
    ap.add_argument("--calib-dir", type=Path)
    ap.add_argument("--calib-images", type=int, default=500)
    ap.add_argument("--workspace-gb", type=float, default=2.0)
    args = ap.parse_args()

    from ultralytics import YOLO

    w = Path(args.weights)
    kw = {"format": "engine", "imgsz": 640, "batch": 1, "dynamic": False, "device": 0,
          "workspace": args.workspace_gb, "half": args.precision == "fp16",
          "int8": args.precision == "int8"}  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        if args.precision == "int8":
            if not args.calib_dir:
                raise SystemExit("--calib-dir is required for int8")
            kw["data"] = str(calib_yaml(args.calib_dir, args.calib_images, Path(tmp)))
        engine = Path(YOLO(str(w)).export(**kw))
    out = engine.with_name(f"{w.stem}_{args.precision}.engine")
    engine.rename(out)
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    print(json.dumps({"engine": out.name, "precision": args.precision, "sha256": sha}))


if __name__ == "__main__":
    main()
