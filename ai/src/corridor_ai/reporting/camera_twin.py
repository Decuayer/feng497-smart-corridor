"""Dashboard data of the camera-calibrated scenarios: what was counted, what the twin carries,
and how accurate the automatic count is (hand count, edge/reports/flows/).

    python -m corridor_ai.reporting.camera_twin --out dashboard/public/data/camera_twin.json

Numbers only: no pictures, no camera addresses.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from corridor_ai.common.paths import REPO_ROOT

SCENARIOS = REPO_ROOT / "simulation" / "scenarios" / "izmir_twin_v2"
ACCURACY = REPO_ROOT / "edge" / "reports" / "flows" / "accuracy_test.json"
SESSIONS = REPO_ROOT / "edge" / "reports" / "flows" / "sessions"
LANE_MAP = REPO_ROOT / "shared" / "contracts" / "registry" / "lane_map.json"
SCORE_KEYS = ("hand", "automatic", "precision", "recall", "recall_ci95", "count_error_pct")


def camera_lanes() -> dict[str, tuple[str, str]]:
    """Lane of the camera -> (SUMO edge, street), from the lane map (DRAFT contract)."""
    lanes = json.loads(LANE_MAP.read_text("utf-8"))["intersections"]["alsancak_station"]
    return {k: (v["sumo_lane_id"].rsplit("_", 1)[0], v["street"]) for k, v in lanes.items()}


def minutes(cal: dict[str, Any], sessions: Path = SESSIONS) -> list[dict[str, Any]]:
    """Vehicles per minute and SUMO entry, as counted. A minute that was not watched almost
    completely is left out: it would look like less traffic."""
    file = sessions / f"{cal['session']}.json"
    if not file.exists():
        return []
    lanes, rows = camera_lanes(), []
    for b in json.loads(file.read_text("utf-8"))["bins"]:
        if b["coverage"] < 0.95:
            continue
        edges: dict[str, dict[str, float]] = {}
        for lane, v in b["lanes"].items():
            row = edges.setdefault(lanes[lane][0], {"vehicles": 0, "queue_m": 0.0})
            row["vehicles"] += v["inbound"]
            row["queue_m"] = max(row["queue_m"], v["mean_queue_m"])  # longest lane
        rows.append({"time": b["start_local"][11:16], "edges": edges})
    return rows


def twin_range(cal: dict[str, Any], edge: str) -> list[float]:
    """Lowest and highest 5-min flow of the simulation, all seeds."""
    flows = [r["model_vph"] for r in cal["rows"] if r["edge"] == edge]
    return [min(flows), max(flows)]


def session(cal: dict[str, Any]) -> dict[str, Any]:
    streets = dict(camera_lanes().values())
    return {
        "scenario": cal["scenario"],
        "start_local": cal["start_local"],
        "seeds": cal["seeds"],
        "geh_share_below_5": cal["geh_share_below_5"],
        "geh_target_met": cal["geh_target_met"],
        "edges": {
            e: {
                "street": streets[e],
                "counted_range_vph": [v["counted_min_vph"], v["counted_max_vph"]],
                "twin_range_vph": twin_range(cal, e),
                "counted_vph": v["counted_mean_vph"],
                "twin_vph": v["model_mean_vph"],
                "without_camera_vph": v["planned_without_camera_vph"],
            }
            for e, v in cal["edges"].items()
        },
        "minutes": minutes(cal),
    }


def build(scenarios: Path = SCENARIOS, accuracy: Path = ACCURACY) -> dict[str, Any]:
    files = sorted(scenarios.glob("camera_calibrated_*/calibration.json"))
    acc = json.loads(accuracy.read_text("utf-8")) if accuracy.exists() else None
    return {
        "source": "counts: Tekel camera (numbers only); twin: SUMO izmir_twin_v2 (simulation)",
        "sessions": [session(json.loads(f.read_text("utf-8"))) for f in files],
        "accuracy": acc
        and {
            "window_s": acc["window_s"],
            "all": {k: acc["all"][k] for k in SCORE_KEYS},
            "without_motorcycles": {k: acc["without_motorcycles"][k] for k in SCORE_KEYS},
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    res = build()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, ensure_ascii=False, allow_nan=False), "utf-8")
    print(f"{args.out}: {len(res['sessions'])} session(s), accuracy {res['accuracy'] is not None}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
