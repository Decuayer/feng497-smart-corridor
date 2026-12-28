"""Charts of the detection report from eval_public.json (no images of frames, plots only).

python edge/scripts/detection/figures.py [--eval edge/reports/detection/eval_public.json]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

SOURCE = ("Source: {src}; held-out real-only test split (Open Images V7 validation+test, "
          "{n} images); one training run (seed 0).")  # fmt: skip
LABEL = {"before": "Stock COCO YOLOv8n (classes mapped)", "after": "Fine-tuned izmir_v1"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", type=Path, default=Path("edge/reports/detection/eval_public.json"))
    ap.add_argument("--out", type=Path, default=Path("edge/reports/detection/figures"))
    args = ap.parse_args()
    d = json.loads(args.eval.read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    n_img = d["models"]["after"]["images"]
    src = SOURCE.format(src=args.eval.as_posix(), n=n_img)

    fig, axs = plt.subplots(1, 2, figsize=(13, 5.6))
    for ax, lab in zip(axs, ("before", "after"), strict=True):
        cmd = d["models"][lab]["confusion_matrix"]
        keep = [i for i, n in enumerate(cmd["labels"]) if n != "fire_truck"]
        cm = np.array(cmd["rows_truth"], float)[np.ix_(keep, keep)]
        names = [cmd["labels"][i].replace("light_commercial", "light comm.") for i in keep]
        norm = cm / np.maximum(cm.sum(1, keepdims=True), 1)
        ax.imshow(norm, cmap="Blues", vmin=0, vmax=1)
        for i in range(len(names)):
            for j in range(len(names)):
                if cm[i, j]:
                    ax.text(j, i, int(cm[i, j]), ha="center", va="center", fontsize=8,
                            color="white" if norm[i, j] > 0.5 else "black")  # fmt: skip
        ax.set_xticks(range(len(names)), names, rotation=40, ha="right", fontsize=8)
        ax.set_yticks(range(len(names)), names, fontsize=8)
        ax.set_xlabel("predicted")
        ax.set_ylabel("ground truth")
        ax.set_title(LABEL[lab], fontsize=10)
    fig.text(0.01, 0.01, src + " Conf 0.25, IoU 0.45; cells = counts, colour = row share; "
             "fire_truck has no test data.", fontsize=7, color="#555")  # fmt: skip
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(args.out / "confusion_matrix.png", dpi=130)

    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    cls = ["car", "bus", "light_commercial", "motorcycle", "ambulance"]
    x = np.arange(len(cls))
    for k, (lab, colour) in enumerate((("before", "#9aa5b1"), ("after", "#2b6cb0"))):
        v = [d["models"][lab]["per_class"][c]["ap50"] for c in cls]
        ax.bar(x + (k - 0.5) * 0.38, v, 0.38, label=LABEL[lab], color=colour)
    ax.set_xticks(x, [c.replace("_", " ") for c in cls])
    ax.set_ylabel("AP50")
    ax.set_ylim(0, 1)
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("AP50 per class", fontsize=10)
    fig.text(0.01, 0.01, src + " COCO has no ambulance class (0 by design).", fontsize=6.5,
             color="#555")  # fmt: skip
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(args.out / "ap50_per_class.png", dpi=130)
    print(f"written {args.out}")


if __name__ == "__main__":
    main()
