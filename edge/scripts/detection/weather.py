"""Recall under synthetic night, rain and fog, on the held-out real test pictures of izmir_v1.

    python edge/scripts/detection/weather.py --model live=edge/models/yolov8n.pt:coco \
        --model offline=edge/models/yolov8m.pt:coco

Changed copies live in a temporary directory and are deleted; only aggregate numbers and a chart
are written (edge/reports/detection/weather.json, figures/weather_recall.png).
"""

from __future__ import annotations

import argparse
import json
import tempfile
import zlib
from pathlib import Path

import cv2
from evaluate import evaluate

from corridor_edge.detect.weather import CONDITIONS, apply

LABEL = {"clear": "Açık", "night": "Gece", "night_heavy": "Karanlık gece", "rain": "Yağmur",
         "rain_heavy": "Şiddetli yağmur", "fog": "Sis", "fog_heavy": "Yoğun sis"}  # fmt: skip
NAMES = {"live": "Canlı model ({})", "offline": "Çevrimdışı, büyük model ({})"}
CLASSES = ("car", "bus", "light_commercial", "motorcycle")


def overall_recall(per: dict) -> float:
    """Found vehicles / labelled vehicles over the classes that both models know."""
    n = sum(per[c]["instances"] for c in CLASSES)
    return sum(per[c].get("recall", 0) * per[c]["instances"] for c in CLASSES) / n


def figure(res: dict, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4.4))
    models = list(res["models"])
    for k, (m, colour) in enumerate(zip(models, ("#2b6cb0", "#dd8a2b"), strict=False)):
        v = [100 * res["models"][m][c]["recall"] for c in CONDITIONS]
        x = [i + (k - 0.5) * 0.38 for i in range(len(v))]
        ax.bar(x, v, 0.36, color=colour, label=NAMES.get(m, m).format(res["names"][m]))
        for a, b in zip(x, v, strict=True):
            ax.text(a, b + 1, f"{b:.0f}", ha="center", fontsize=9)
    ax.set_xticks(range(len(CONDITIONS)), [LABEL[c] for c in CONDITIONS])
    ax.set_ylabel("Bulunan araçlar (%)")
    ax.set_ylim(0, 100)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, loc="upper right", ncols=2)
    ax.set_title("Benzetilmiş gece, yağmur ve siste araçların ne kadarı bulunuyor?", loc="left")
    fig.text(0.01, 0.01, f"Kaynak: edge/reports/detection/weather.json; {res['images']} gerçek "
             "fotoğraf (Open Images V7 test), hava koşulu görüntü işlemeyle eklendi (VARSAYIM); "
             "güven eşiği 0,25, IoU 0,5.", fontsize=7, color="#555")  # fmt: skip
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    for ext in ("png", "svg"):
        fig.savefig(out.with_suffix(f".{ext}"), dpi=150)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--data", type=Path, default=Path("data/raw/detection/izmir_v1"))
    ap.add_argument("--model", action="append", required=True, metavar="LABEL=PATH[:coco]")
    ap.add_argument("--device", default="mps")
    ap.add_argument("--out", type=Path, default=Path("edge/reports/detection"))
    args = ap.parse_args()
    res: dict = {"conf": 0.25, "classes": CLASSES, "names": {}, "models": {}}
    images = sorted((args.data / "images" / "test").glob("*.jpg"))
    res["images"] = len(images)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "labels").mkdir()
        (root / "labels" / "test").symlink_to((args.data / "labels" / "test").resolve())
        (root / "images" / "test").mkdir(parents=True)
        for cond in CONDITIONS:
            for p in images:
                img = apply(cv2.imread(str(p)), cond, zlib.crc32(p.name.encode()))
                cv2.imwrite(str(root / "images" / "test" / p.name), img,
                            [cv2.IMWRITE_JPEG_QUALITY, 92])  # fmt: skip
            for spec in args.model:
                label, _, path = spec.partition("=")
                weights, _, tag = path.partition(":")
                res["names"][label] = Path(weights).stem
                r = evaluate(weights, tag == "coco", root, 0.25, args.device, single=True)
                per = r["per_class"]
                res["models"].setdefault(label, {})[cond] = {
                    "recall": round(overall_recall(per), 4),
                    "per_class": {c: {k: round(per[c].get(k, 0.0), 4)
                                      for k in ("instances", "recall", "precision", "ap50")}
                                  for c in CLASSES}}  # fmt: skip
                print(cond, label, res["models"][label][cond]["recall"], flush=True)
    (args.out / "weather.json").write_text(json.dumps(res, indent=1) + "\n")
    figure(res, args.out / "figures" / "weather_recall")


if __name__ == "__main__":
    main()
