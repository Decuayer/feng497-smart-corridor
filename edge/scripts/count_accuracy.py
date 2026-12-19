"""Compare the automatic line crossings of a recording with a hand count.

    python edge/scripts/count_accuracy.py --hand edge/reports/flows/hand_tekel_midday.csv \
        --auto data/raw/tekel_flows/<session>/crossings.csv \
        --index data/raw/tekel_flows/<session>/index.jsonl --out edge/reports/flows/accuracy.json

Hand count (CSV, no pictures): line_id, t_in_s, t_out_s, cls. `t_in_s` is when the front of the
vehicle reaches the count line and `t_out_s` when its tail has left it, in seconds after the first
picture: a vehicle that waits on the line has a long interval.
Matching: an automatic inbound crossing and a hand-counted vehicle of the same line match if the
crossing lies inside the interval, +/- --tolerance. Each is used once, and the assignment has the
most matches possible. Classes are compared afterwards, on the matches.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

Z = 1.96


def wilson(k: int, n: int) -> tuple[float, float] | None:
    """95 % Wilson interval of a share k/n."""
    if not n:
        return None
    p, d = k / n, 1 + Z**2 / n
    mid = (p + Z**2 / (2 * n)) / d
    half = Z * math.sqrt(p * (1 - p) / n + Z**2 / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def match(hand: list[tuple[float, float]], auto: list[float], tol: float) -> dict[int, int]:
    """Largest one-to-one assignment {hand index: auto index}."""
    taken: dict[int, int] = {}  # auto -> hand

    def place(h: int, seen: set[int]) -> bool:
        lo, hi = hand[h]
        for a, t in enumerate(auto):
            if a not in seen and lo - tol <= t <= hi + tol:
                seen.add(a)
                if a not in taken or place(taken[a], seen):
                    taken[a] = h
                    return True
        return False

    for h in sorted(range(len(hand)), key=lambda i: hand[i][1] - hand[i][0]):
        place(h, set())
    return {h: a for a, h in taken.items()}


def score(hand: list[dict], auto: list[dict], start: float, end: float, tol: float) -> dict:
    """Counts, precision and recall of one line (or of several together)."""
    tp = same = n_auto = outbound = 0
    missed: dict[str, int] = {}
    for line in sorted({h["line_id"] for h in hand}):
        hs = [h for h in hand if h["line_id"] == line]
        near = [a for a in auto if a["line_id"] == line and start - tol <= a["t"] <= end + tol]
        ins = [a for a in near if a["direction"] == "inbound"]
        outbound += sum(a["direction"] != "inbound" and start <= a["t"] < end for a in near)
        m = match([(h["t_in"], h["t_out"]) for h in hs], [a["t"] for a in ins], tol)
        used = set(m.values())
        # a crossing just outside the window only counts if it belongs to a counted vehicle
        n_auto += sum(i in used or start <= a["t"] < end for i, a in enumerate(ins))
        tp += len(m)
        same += sum(hs[h]["cls"] == ins[a]["cls"] for h, a in m.items())
        for i, h in enumerate(hs):
            if i not in m:
                missed[h["cls"]] = missed.get(h["cls"], 0) + 1
    n = len(hand)
    return {
        "hand": n,
        "automatic": n_auto,
        "matched": tp,
        "precision": tp / n_auto if n_auto else None,
        "precision_ci95": wilson(tp, n_auto),
        "recall": tp / n if n else None,
        "recall_ci95": wilson(tp, n),
        "count_error_pct": 100 * (n_auto - n) / n if n else None,
        "same_class": same,
        "missed_by_class": missed,
        "wrong_direction_crossings": outbound,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hand", type=Path, required=True)
    ap.add_argument("--auto", type=Path, required=True)
    ap.add_argument("--index", type=Path, required=True)
    ap.add_argument("--window", type=float, nargs=2, default=(60, 360), metavar=("FROM", "TO"))
    ap.add_argument("--tolerance", type=float, default=1.0)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    with args.index.open(encoding="utf-8") as f:
        t0 = json.loads(f.readline())["t"]
    with args.hand.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(ln for ln in f if not ln.startswith("#")))
    hand = [r | {"t_in": float(r["t_in_s"]), "t_out": float(r["t_out_s"])} for r in rows]
    with args.auto.open(encoding="utf-8") as f:
        auto = [r | {"t": float(r["t"]) - t0} for r in csv.DictReader(f)]
    a, b = args.window
    motor = [h for h in hand if h["cls"] != "motorcycle"]
    lines = sorted({h["line_id"] for h in hand})
    out = {
        "session": args.index.parent.name,
        "window_s": [a, b],
        "tolerance_s": args.tolerance,
        "all": score(hand, auto, a, b, args.tolerance),
        "without_motorcycles": score(motor, auto, a, b, args.tolerance),
        "lines": {
            x: score([h for h in hand if h["line_id"] == x], auto, a, b, args.tolerance)
            for x in lines
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1) + "\n", "utf-8")
    for name, r in [("all", out["all"]), ("no motorcycles", out["without_motorcycles"]),
                    *out["lines"].items()]:  # fmt: skip
        print(name, {k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()})


if __name__ == "__main__":
    main()
