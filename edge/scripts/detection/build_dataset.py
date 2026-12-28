"""Build the detection dataset (YOLO format) from Open Images V7 boxes.

    python edge/scripts/detection/build_dataset.py [--per-class 700] [--test-others 500]

Inputs (gitignored, see edge/docs/dataset.md): data/raw/detection/openimages/meta/
*.vehicles.csv (the official box files filtered to the vehicle classes). Output:
data/raw/detection/izmir_v1/{images,labels}/{train,val,test}, dataset.yaml and manifest.json.

Splits follow the source: train/val come from the Open Images *train* split, the real-only
test set from the Open Images *validation + test* splits, so no image (or near-duplicate
upload) is in both. Synthetic composites and Tekel frames are added by other scripts, to
train/val only.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
META = REPO / "data" / "raw" / "detection" / "openimages" / "meta"
OUT = REPO / "data" / "raw" / "detection" / "izmir_v1"
CLASSES = ["car", "bus", "light_commercial", "motorcycle", "ambulance", "fire_truck"]
# Open Images label -> project class. ASSUMPTION: Truck -> light_commercial as in the COCO
# class map (central Izmir trucks are mostly vans and pickups); taxis and limousines are cars.
OI = {
    "/m/0k4j": "car", "/m/0pg52": "car", "/m/01lcw4": "car",
    "/m/01bjv": "bus",
    "/m/0h2r6": "light_commercial", "/m/07r04": "light_commercial",
    "/m/04_sv": "motorcycle",
    "/m/012n7d": "ambulance",
}  # fmt: skip
URL = "https://open-images-dataset.s3.amazonaws.com/{split}/{id}.jpg"
LICENCE = "Open Images V7: annotations CC BY 4.0 (Google); images listed as CC BY 2.0 (Flickr)"


def read_boxes(path: Path) -> dict[str, list[tuple[str, float, float, float, float]]]:
    boxes: dict[str, list] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cls = OI.get(r["LabelName"])
            if cls is None or r["IsDepiction"] == "1":  # drawings, toys
                continue
            x0, x1, y0, y1 = (float(r[k]) for k in ("XMin", "XMax", "YMin", "YMax"))
            boxes[r["ImageID"]].append((cls, x0, x1, y0, y1))
    return boxes


def pick(boxes: dict, per_class: int, rng: random.Random, must: str = "ambulance") -> list[str]:
    """Every image with `must`, then up to per_class images per other class (rarest first)."""
    by_class: dict[str, list[str]] = defaultdict(list)
    for img, bs in sorted(boxes.items()):
        for c in {b[0] for b in bs}:
            by_class[c].append(img)
    chosen = set(by_class.get(must, []))
    for c in sorted(by_class, key=lambda c: len(by_class[c])):
        if c == must:
            continue
        pool = [i for i in by_class[c] if i not in chosen]
        rng.shuffle(pool)
        have = sum(1 for i in chosen if any(b[0] == c for b in boxes[i]))
        chosen.update(pool[: max(0, per_class - have)])
    return sorted(chosen)


def fetch(split: str, img: str, dest: Path) -> bool:
    if dest.exists():
        return True
    try:
        with urllib.request.urlopen(URL.format(split=split, id=img), timeout=30) as r:
            data = r.read()
    except OSError:
        return False
    dest.write_bytes(data)
    return True


def write_label(path: Path, bs: list) -> None:
    lines = []
    for cls, x0, x1, y0, y1 in bs:
        cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        lines.append(f"{CLASSES.index(cls)} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
    path.write_text("\n".join(lines) + "\n", "utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--per-class", type=int, default=700, help="train images per class")
    ap.add_argument("--test-others", type=int, default=120, help="test images per other class")
    ap.add_argument("--val-share", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args(argv)
    rng = random.Random(args.seed)
    train_b = read_boxes(META / "oidv6-train-annotations-bbox.vehicles.csv")
    test_b = {**read_boxes(META / "validation-annotations-bbox.vehicles.csv")}
    test_src = {i: "validation" for i in test_b}
    for i, bs in read_boxes(META / "test-annotations-bbox.vehicles.csv").items():
        test_b[i], test_src[i] = bs, "test"
    train_imgs = pick(train_b, args.per_class, rng)
    rng.shuffle(train_imgs)
    n_val = round(len(train_imgs) * args.val_share)
    plan = [("val", "train", i, train_b[i]) for i in train_imgs[:n_val]]
    plan += [("train", "train", i, train_b[i]) for i in train_imgs[n_val:]]
    plan += [("test", test_src[i], i, test_b[i]) for i in pick(test_b, args.test_others, rng)]
    for s in ("train", "val", "test"):
        (OUT / "images" / s).mkdir(parents=True, exist_ok=True)
        (OUT / "labels" / s).mkdir(parents=True, exist_ok=True)

    def job(item):
        split, src, img, bs = item
        ok = fetch(src, img, OUT / "images" / split / f"oi_{img}.jpg")
        if ok:
            write_label(OUT / "labels" / split / f"oi_{img}.txt", bs)
        return item, ok

    entries, missing = [], 0
    with ThreadPoolExecutor(args.workers) as ex:
        for (split, src, img, bs), ok in ex.map(job, plan):
            if not ok:
                missing += 1
                continue
            entries.append({"file": f"oi_{img}.jpg", "split": split, "source": "open_images_v7",
                            "source_split": src, "synthetic": False,
                            "boxes": dict(Counter(b[0] for b in bs))})  # fmt: skip
    (OUT / "dataset.yaml").write_text(
        f"path: {OUT}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n"
        + "".join(f"  {k}: {c}\n" for k, c in enumerate(CLASSES)),
        "utf-8",
    )
    csv_hash = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(META.glob("*.csv"))
    }
    summary = {s: dict(sum((Counter(e["boxes"]) for e in entries if e["split"] == s),
                           Counter())) for s in ("train", "val", "test")}  # fmt: skip
    manifest = {"classes": CLASSES, "seed": args.seed, "licence": {"open_images_v7": LICENCE},
                "inputs_sha256": csv_hash, "missing_downloads": missing,
                "boxes_per_split": summary, "images": entries}  # fmt: skip
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1), "utf-8")
    print(json.dumps({"images": Counter(e["split"] for e in entries), "boxes": summary,
                      "missing": missing}, indent=1))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
