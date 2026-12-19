"""Offline flow counting of a recorded session (`corridor_edge flows <session dir>`).

Reads `index.jsonl` and the pictures written by `record-flows`, runs the detector (results are
cached in `detections.jsonl`, keyed by weights, picture size and confidence, so tracking and
counting can be tuned and re-run without YOLO), then the tracker, the count lines and the bins.

Writes into the session folder (local, gitignored):
`flows_1min.jsonl`, `flows_5min.jsonl` (bins), `crossings.csv` (one row per counted
vehicle), `flows_summary.json` (totals, coverage, gaps, rates, inference timing).
"""

from __future__ import annotations

import csv
import json
import time
from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np

from corridor_edge.detect.detector import Detection, Detector
from corridor_edge.roi.models import Roi

from .engine import FlowEngine, FlowSettings


def read_index(directory: Path) -> list[dict]:
    rows = []
    with (directory / "index.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    rows.sort(key=lambda r: r["seq"])
    return rows


def load_cache(path: Path, weights: str | None) -> dict[int, list[Detection]]:
    if not path.exists():
        return {}
    out: dict[int, list[Detection]] = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row.get("weights") != weights:
                continue
            out[row["seq"]] = [Detection(d[0], d[1], tuple(d[2])) for d in row["boxes"]]
    return out


def detect_all(
    directory: Path,
    index: list[dict],
    detector: Detector,
    batch: int = 8,
    timings: list[float] | None = None,
) -> dict[int, list[Detection]]:
    """Detections of every picture, from the cache where possible."""
    cache_path = directory / "detections.jsonl"
    key = getattr(detector, "cache_key", detector.weights_hash)
    cached = load_cache(cache_path, key)
    todo = [r for r in index if r["seq"] not in cached]
    with cache_path.open("a", encoding="utf-8") as cache:
        for i in range(0, len(todo), batch):
            rows = todo[i : i + batch]
            images = [cv2.imread(str(directory / r["file"])) for r in rows]
            ok = [(r, im) for r, im in zip(rows, images, strict=True) if im is not None]
            if not ok:
                continue
            began = time.perf_counter()
            results = detector.predict([im for _, im in ok])
            if timings is not None:
                timings.append((time.perf_counter() - began) * 1000 / len(ok))
            for (r, _), dets in zip(ok, results, strict=True):
                cached[r["seq"]] = dets
                line = {
                    "seq": r["seq"],
                    "weights": key,
                    "boxes": [[d.cls, d.conf, [round(v, 1) for v in d.xyxy]] for d in dets],
                }
                cache.write(json.dumps(line) + "\n")
    return cached


def frames_with_gaps(index: list[dict], max_gap_s: float) -> Iterator[tuple[dict, bool]]:
    """(row, gap_before): a new connection or a pause longer than max_gap_s is a gap."""
    previous = None
    for row in index:
        gap = previous is not None and (
            row["connection"] != previous["connection"] or row["t"] - previous["t"] > max_gap_s
        )
        yield row, gap
        previous = row


def run_offline(
    directory: Path,
    roi: Roi,
    detector: Detector,
    settings: FlowSettings | None = None,
) -> dict:
    settings = settings or FlowSettings()
    index = read_index(directory)
    if not index:
        raise ValueError(f"{directory}: no pictures in index.jsonl")
    timings: list[float] = []
    detections = detect_all(directory, index, detector, timings=timings)
    engine = FlowEngine(roi, settings)
    gaps = []
    for row, gap in frames_with_gaps(index, settings.max_gap_s):
        if gap:
            engine.gap()
            gaps.append(row["t"])
        engine.process(detections.get(row["seq"], []), row["t"], row["width"], row["height"])
    for bin_s, name in ((60, "flows_1min.jsonl"), (300, "flows_5min.jsonl")):
        with (directory / name).open("w", encoding="utf-8") as f:
            for row in engine.rows(bin_s):
                f.write(json.dumps(row) + "\n")
    with (directory / "crossings.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t", "line_id", "lane", "track_id", "cls", "direction", "x", "y"])
        for c in engine.crossings:
            w.writerow([round(c.t, 3), c.line_id, c.lane, c.track_id, c.cls, c.direction,
                        round(c.point[0], 1), round(c.point[1], 1)])  # fmt: skip
    duration = index[-1]["t"] - index[0]["t"]
    per_lane: dict[str, dict] = {}
    for lane in roi.lanes:
        inbound = [c for c in engine.crossings if c.lane == lane.id and c.direction == "inbound"]
        by_class: dict[str, int] = {}
        for c in inbound:
            by_class[c.cls] = by_class.get(c.cls, 0) + 1
        outbound = [c for c in engine.crossings if c.lane == lane.id and c.direction != "inbound"]
        per_lane[lane.id] = {
            "inbound": len(inbound),
            "outbound": len(outbound),
            "inbound_by_class": dict(sorted(by_class.items())),
        }
    observed = sum(r["observed_s"] for r in engine.rows(60))
    summary = {
        "session": directory.name,
        "camera_id": roi.camera_id,
        "pictures": len(index),
        "first_t": index[0]["t"],
        "last_t": index[-1]["t"],
        "span_s": round(duration, 1),
        "observed_s": round(observed, 1),
        "coverage": round(observed / duration, 3) if duration > 0 else None,
        "mean_rate_hz": round(len(index) / duration, 2) if duration > 0 else None,
        "gaps": len(gaps),
        "lanes": per_lane,
        "inbound_flow_veh_h": {
            k: round(v["inbound"] / observed * 3600, 1) if observed > 0 else None
            for k, v in per_lane.items()
        },
        "detector": {"name": detector.name, "device": detector.device,
                     "weights": detector.weights_hash},  # fmt: skip
        "inference_ms_per_picture": {
            "p50": round(float(np.percentile(timings, 50)), 1) if timings else None,
            "p95": round(float(np.percentile(timings, 95)), 1) if timings else None,
            "batches": len(timings),
        },
        "settings": settings.model_dump(),
    }
    (directory / "flows_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )
    return summary
