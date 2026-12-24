"""Numbers of a counted session that may leave this computer (the repository is public).

    python -m corridor_edge.flow.publish data/raw/tekel_flows/20261218T0900Z_midday

Writes edge/reports/flows/sessions/<session>.json: vehicles per lane and minute and the queue.
No picture, no address, no single vehicle (crossing times and tracks stay in data/raw/).
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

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
                "start_local": datetime.fromisoformat(b["bin_start"])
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("session", type=Path)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{args.session.name}.json"
    path.write_text(json.dumps(published(args.session), indent=1) + "\n", "utf-8")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
