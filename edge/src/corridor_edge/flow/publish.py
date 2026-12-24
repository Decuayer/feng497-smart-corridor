"""Numbers of a counted session that may leave this computer (the repository is public).

    python -m corridor_edge.flow.publish data/raw/tekel_flows/20261218T0900Z_midday

Writes edge/reports/flows/sessions/<session>.json: vehicles per lane and minute and the queue,
and <session>.replay.json: how many vehicles are present and stopped per lane, once per second
(for the RECORDED camera of the demo). No picture, no address, no box, no single vehicle
(positions, crossing times and tracks stay in data/raw/).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from corridor_edge import paths
from corridor_edge.roi.models import Roi

from .engine import FlowEngine
from .offline import frames_with_gaps, load_cache, read_index

OUT = Path(__file__).resolve().parents[3] / "reports" / "flows" / "sessions"
LOCAL = ZoneInfo("Europe/Istanbul")


def published(session: Path) -> dict[str, Any]:
    bins = [json.loads(x) for x in (session / "flows_1min.jsonl").open()]
    return {
        "session": session.name,
        "camera_id": bins[0]["camera_id"],
        "source": "automatic counts of a recorded session (numbers only)",
        "bin_s": bins[0]["bin_s"],
        "bins": [
            {
                "start_local": datetime.fromisoformat(b["bin_start"].replace("Z", "+00:00"))  # 3.10
                .astimezone(LOCAL)
                .isoformat(timespec="minutes"),
                "coverage": round(b["coverage"], 2),
                "lanes": {
                    lane["id"]: {
                        "inbound": lane["inbound"],
                        "mean_queue_m": round(lane["mean_queue_m"], 1),
                    }
                    for lane in b["lanes"]
                },
            }
            for b in bins
        ],
    }


def replay(session: Path) -> dict[str, Any]:
    """One row per second: [second, {class: vehicles}, {lane: [present, stopped]}]."""
    index = read_index(session)
    first = json.loads((session / "detections.jsonl").open().readline())
    boxes = load_cache(session / "detections.jsonl", first["weights"])
    camera = json.loads((session / "flows_1min.jsonl").open().readline())["camera_id"]
    engine = FlowEngine(Roi.load(paths.ROI / f"{camera}.yaml"))
    start, rows = int(index[0]["t"]), {}
    for row, gap in frames_with_gaps(index, engine.settings.max_gap_s):
        if gap:
            engine.gap()
        found = boxes.get(row["seq"], [])
        engine.process(found, row["t"], row["width"], row["height"])
        lanes = {k: [s.present, s.stopped] for k, s in engine.samples.items()}
        classes = dict(sorted(Counter(d.cls for d in found).items()))
        rows[int(row["t"]) - start] = [classes, lanes]  # the last picture of the second
    return {
        "session": session.name,
        "camera_id": camera,
        "source": "automatic counts of a recorded session (numbers only)",
        "start": datetime.fromtimestamp(start, timezone.utc).isoformat().replace("+00:00", "Z"),
        "seconds": [[s, *v] for s, v in sorted(rows.items())],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("session", type=Path)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{args.session.name}.json"
    path.write_text(json.dumps(published(args.session), indent=1) + "\n", "utf-8")
    print(path)
    path = args.out / f"{args.session.name}.replay.json"
    path.write_text(json.dumps(replay(args.session), separators=(",", ":")) + "\n", "utf-8")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
