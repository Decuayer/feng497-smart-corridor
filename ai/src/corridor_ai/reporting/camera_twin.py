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
SCORE_KEYS = ("hand", "automatic", "precision", "recall", "recall_ci95", "count_error_pct")


def session(cal: dict[str, Any]) -> dict[str, Any]:
    return {
        "scenario": cal["scenario"],
        "start_local": cal["start_local"],
        "seeds": cal["seeds"],
        "geh_share_below_5": cal["geh_share_below_5"],
        "geh_target_met": cal["geh_target_met"],
        "edges": {
            e: {
                "counted_vph": v["counted_mean_vph"],
                "twin_vph": v["model_mean_vph"],
                "without_camera_vph": v["planned_without_camera_vph"],
            }
            for e, v in cal["edges"].items()
        },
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
