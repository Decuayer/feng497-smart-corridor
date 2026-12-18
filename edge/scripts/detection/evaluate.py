"""Evaluate detectors on the held-out REAL-ONLY test split of izmir_v1 (same code for all).

    python edge/scripts/detection/evaluate.py \
        --model after=data/raw/detection/runs/izmir_v1_public/weights/best.pt \
        --model before=edge/models/yolov8n.pt:coco \
        --out edge/reports/detection/eval_public.json

A model tagged ``:coco`` is the stock COCO YOLOv8n; its classes are mapped to ours:
car -> car, bus -> bus, truck -> light_commercial (ASSUMPTION: COCO "truck" also covers heavy
trucks), motorcycle -> motorcycle. COCO has no ambulance or fire truck: recall 0 by design.

Metrics per class: precision and recall at the deployment confidence (--conf, default 0.25) and
IoU 0.5, AP50 and AP50-95 (ultralytics ap_per_class, all-point interpolation), and a confusion
matrix (rows = ground truth, columns = prediction, last = background) at --conf and IoU 0.45,
same-class detections matched first.
Only aggregate numbers are written: no images, no file names.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import yaml

NAMES = ["car", "bus", "light_commercial", "motorcycle", "ambulance", "fire_truck"]
COCO_MAP = {2: 0, 5: 1, 7: 2, 3: 3}  # COCO id -> our id
IOUS = np.linspace(0.5, 0.95, 10)


def _iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU matrix of xyxy boxes a (n,4) and b (m,4)."""
    if not len(a) or not len(b):
        return np.zeros((len(a), len(b)))
    tl = np.maximum(a[:, None, :2], b[None, :, :2])
    br = np.minimum(a[:, None, 2:], b[None, :, 2:])
    inter = np.prod(np.clip(br - tl, 0, None), axis=2)
    area = lambda x: np.prod(x[:, 2:] - x[:, :2], axis=1)  # noqa: E731
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


def _labels(path: Path, w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
    if not path.exists():
        return np.zeros(0, int), np.zeros((0, 4))
    rows = [list(map(float, ln.split())) for ln in path.read_text().splitlines() if ln.strip()]
    if not rows:
        return np.zeros(0, int), np.zeros((0, 4))
    a = np.array(rows)
    c, xc, yc, bw, bh = a[:, 0].astype(int), a[:, 1] * w, a[:, 2] * h, a[:, 3] * w, a[:, 4] * h
    return c, np.stack([xc - bw / 2, yc - bh / 2, xc + bw / 2, yc + bh / 2], 1)


def _match(pc, pb, gc, gb) -> np.ndarray:
    """(n_pred, 10) true-positive matrix, greedy by IoU per threshold (ultralytics style)."""
    tp = np.zeros((len(pc), len(IOUS)), bool)
    if not len(pc) or not len(gc):
        return tp
    iou = _iou(gb, pb) * (gc[:, None] == pc[None, :])
    for k, t in enumerate(IOUS):
        gi, pi = np.nonzero(iou >= t)
        if not len(gi):
            continue
        order = np.argsort(-iou[gi, pi])
        gi, pi = gi[order], pi[order]
        _, first_p = np.unique(pi, return_index=True)
        gi, pi = gi[np.sort(first_p)], pi[np.sort(first_p)]
        _, first_g = np.unique(gi, return_index=True)
        tp[pi[first_g], k] = True
    return tp


def evaluate(weights: str, coco: bool, root: Path, conf: float, device: str) -> dict:
    from ultralytics import YOLO

    model = YOLO(weights)
    images = sorted((root / "images" / "test").glob("*.jpg"))
    nc = len(NAMES)
    tps, confs, pcls, tcls = [], [], [], []
    cm = np.zeros((nc + 1, nc + 1), int)
    hits = np.zeros(nc)  # TP at the deployment confidence, IoU 0.5
    fps = np.zeros(nc)
    for batch in range(0, len(images), 16):
        chunk = images[batch : batch + 16]
        for img, res in zip(chunk, model.predict([str(p) for p in chunk], conf=0.001, iou=0.7,
                                                  max_det=300, device=device, verbose=False),
                            strict=True):  # fmt: skip
            h, w = res.orig_shape
            gc, gb = _labels(root / "labels" / "test" / f"{img.stem}.txt", w, h)
            b = res.boxes
            pc, pb, ps = b.cls.cpu().numpy().astype(int), b.xyxy.cpu().numpy(), b.conf.cpu().numpy()
            if coco:
                keep = np.isin(pc, list(COCO_MAP))
                pc, pb, ps = np.array([COCO_MAP[c] for c in pc[keep]], int), pb[keep], ps[keep]
            tp = _match(pc, pb, gc, gb)
            tps.append(tp), confs.append(ps), pcls.append(pc), tcls.append(gc)
            sel = ps >= conf
            for c, t in zip(pc[sel], tp[sel, 0], strict=True):
                (hits if t else fps)[c] += 1
            # confusion matrix at conf and IoU 0.45: each ground-truth box takes an unused
            # detection with IoU >= 0.45, a same-class one first (one object often gets two
            # boxes of different classes); detections left over count as background rows
            dc, db = pc[sel], pb[sel]
            iou = _iou(gb, db) if len(dc) else np.zeros((len(gc), 0))
            used: set[int] = set()
            for gi in range(len(gc)):
                cand = [j for j in range(len(dc)) if j not in used and iou[gi, j] >= 0.45]
                same = [j for j in cand if dc[j] == gc[gi]]
                pick = max(same or cand, key=lambda j: iou[gi, j]) if cand else None
                if pick is None:
                    cm[gc[gi], nc] += 1
                else:
                    used.add(pick)
                    cm[gc[gi], dc[pick]] += 1
            for j in range(len(dc)):
                if j not in used:
                    cm[nc, dc[j]] += 1
    from ultralytics.utils.metrics import ap_per_class

    tp, cf, pc, tc = (np.concatenate(x) for x in (tps, confs, pcls, tcls))
    _, _, p_f1, r_f1, _, ap, cls, *_ = ap_per_class(tp, cf, pc, tc)
    n_gt = np.bincount(tc, minlength=nc)
    per = {}
    for c, name in enumerate(NAMES):
        row = {"instances": int(n_gt[c])}
        if n_gt[c]:
            row["recall"] = float(hits[c] / n_gt[c])
            row["precision"] = float(hits[c] / (hits[c] + fps[c])) if hits[c] + fps[c] else 0.0
            if c in cls:
                i = list(cls).index(c)
                row |= {
                    "ap50": float(ap[i, 0]),
                    "ap50_95": float(ap[i].mean()),
                    "precision_maxf1": float(p_f1[i]),
                    "recall_maxf1": float(r_f1[i]),
                }
            else:
                row |= {"ap50": 0.0, "ap50_95": 0.0}
        per[name] = row
    present = [n for n in NAMES if per[n]["instances"]]
    return {
        "weights_sha256": hashlib.sha256(Path(weights).read_bytes()).hexdigest(),
        "coco_mapped": coco,
        "images": len(images),
        "conf": conf,
        "per_class": per,
        "mean": {k: float(np.mean([per[n].get(k, 0.0) for n in present]))
                 for k in ("precision", "recall", "ap50", "ap50_95")},  # fmt: skip
        "confusion_matrix": {"labels": [*NAMES, "background"], "rows_truth": cm.tolist()},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--data", default="data/raw/detection/izmir_v1/dataset.yaml")
    ap.add_argument("--model", action="append", required=True, metavar="LABEL=PATH[:coco]")
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--device", default="mps")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    root = Path(yaml.safe_load(open(args.data))["path"])
    manifest = root / "manifest.json"
    out = {"dataset": {"split": "test (real images only, Open Images validation+test)",
                       "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()
                       if manifest.exists() else None}, "models": {}}  # fmt: skip
    for spec in args.model:
        label, _, path = spec.partition("=")
        coco = path.endswith(":coco")
        out["models"][label] = evaluate(path.removesuffix(":coco"), coco, root, args.conf,
                                        args.device)  # fmt: skip
        m = out["models"][label]["mean"]
        print(label, {k: round(v, 3) for k, v in m.items()})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1), "utf-8")
    print(f"written {args.out}")


if __name__ == "__main__":
    main()
