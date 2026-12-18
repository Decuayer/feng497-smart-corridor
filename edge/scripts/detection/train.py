"""Fine-tune YOLOv8n on the project dataset (config: edge/configs/detection/*.yaml).

    python edge/scripts/detection/train.py --config edge/configs/detection/train_izmir_v1.yaml \
        [--name izmir_v1] [--set epochs=1]

Writes <out_dir>/<name>/weights/{best,last}.pt (gitignored) and prints their sha256.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--name")
    ap.add_argument("--set", nargs="*", default=[], help="train overrides key=value")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(args.config.read_text("utf-8"))
    train = dict(cfg["train"])
    for kv in args.set:
        k, v = kv.split("=", 1)
        train[k] = yaml.safe_load(v)
    from ultralytics import YOLO

    base = REPO / "edge" / "models" / cfg["base_weights"]
    model = YOLO(str(base if base.exists() else cfg["base_weights"]))
    name = args.name or cfg["name"]
    model.train(data=str(REPO / cfg["dataset"]), project=str(REPO / cfg["out_dir"]), name=name,
                exist_ok=True, **train)  # fmt: skip
    wdir = REPO / cfg["out_dir"] / name / "weights"
    for w in ("best.pt", "last.pt"):
        if (wdir / w).exists():
            print(f"{w} sha256 {sha256(wdir / w)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
