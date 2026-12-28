"""The registered final evaluation: every run of docs/congestion/evaluation_plan.md, once.

    python -m corridor_ai.congestion.final --out DIR [--jobs N] [--list]

The runs use the held-out seeds, so it starts only when the plan is REGISTERED and the recommended
package is fixed in configs/strategies.yaml (`final.package`). Interrupted runs resume. Results
v3.0 are a second block with its own plan and seeds: `--block final_v3`
(docs/delivery/evaluation_plan_v3.md).
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
from typing import Any

from corridor_ai.common.paths import REPO_ROOT
from corridor_ai.congestion.evaluate import TEST_SEEDS, portfolio, run_batch

PLAN = REPO_ROOT / "docs" / "congestion" / "evaluation_plan.md"
PRIMARY = "pm_peak_100"
SCENARIOS = (PRIMARY, "am_peak_100", "pm_peak_110", "pm_peak_120", "pm_incident", "event_kordon",
             "offpeak")  # fmt: skip
EV_SCENARIOS = (PRIMARY, "am_peak_100", "offpeak")
DEMAND = (0.8, 0.9, 1.1, 1.2)
LINK_LOSS_S = 3600  # middle of the peak hour (30 min warm-up, 60 min peak)
SENSOR_CASES = {
    "dropout10": {"sensors": {"dropout": 0.1}},
    "dropout30": {"sensors": {"dropout": 0.3}},
    "noise20": {"sensors": {"noise": 0.2}},
    "bias30": {"sensors": {"bias": 0.3}},
    "link_loss": {"link_loss": {"at_s": LINK_LOSS_S}},
}
Job = tuple[str, str, int, float, dict[str, Any] | None]


def registered(plan: str) -> bool:
    """The status line of the plan says REGISTERED (and not DRAFT)."""
    m = re.search(r"^Status: \*\*(\w+)\*\*", plan, re.MULTILINE)
    return bool(m) and m.group(1) == "REGISTERED"


def plan_path(cfg: dict[str, Any]) -> Path:
    plan = cfg["final"].get("plan")
    return REPO_ROOT / plan if plan else PLAN


def jobs(cfg: dict[str, Any], seeds: tuple[int, ...] | None = None) -> list[Job]:
    """`cfg` is the portfolio; `cfg["final"]` = {package, strategies, ablations, measures} and,
    if they differ from results v2.0, {plan, seeds, primary, scenarios, ev_scenarios, ev_variants,
    ev_ceilings, demand}.
    Ablations, demand levels and faults run on the first primary scenario."""
    f = cfg["final"]
    seeds = tuple(seeds or f.get("seeds") or cfg.get("test_seeds") or TEST_SEEDS)
    package, gw = f["package"], {**cfg["green_wave"], **f.get("green_wave", {})}
    primary = f.get("primary", [PRIMARY])[0]
    if package not in f["strategies"]:
        raise ValueError(f"the package {package!r} must be one of the evaluated strategies")
    out: list[Job] = []

    def add(scenario: str, strategy: str, tag: str = "", scale: float = 1.0, **params) -> None:
        p = {**params, "tag": tag} if tag else None
        out.extend((scenario, strategy, s, scale, p) for s in seeds)

    for sc in f.get("scenarios", SCENARIOS):
        for st in f["strategies"]:
            add(sc, st)
    for st in f["ablations"]:
        add(primary, st)
    for m in f["measures"]:  # street measures are built for the two peaks
        for sc in (PRIMARY, "am_peak_100"):
            for st in dict.fromkeys(("b0", "b1", package)):
                add(sc, st, f"m_{m}", measure=m)
    for x in f.get("demand", DEMAND):
        for st in dict.fromkeys(("b0", "b1", package)):
            add(primary, st, f"rob_demand{round(100 * x)}", scale=x)
    for name, params in SENSOR_CASES.items():  # fixed-time plans need no detectors and no link
        add(primary, package, f"rob_{name}", **params)
    for sc in f.get("ev_scenarios", EV_SCENARIOS):
        for st in dict.fromkeys(("b0", package)):
            for v in f.get("ev_variants", ("none", "wave", "none_yield", "wave_yield")):
                add(sc, st, f"ev_{v}", green_wave=gw[v])
        for v in f.get("ev_ceilings", ("ceiling", "ceiling_yield")):
            add(sc, "b0", f"ev_{v}", scale=0.02, green_wave=gw[v])
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=max((os.cpu_count() or 2) - 1, 1))
    ap.add_argument("--list", action="store_true", help="show the runs, start nothing")
    ap.add_argument("--block", default="final", help="`final` = v2.0, `final_v3` = v3.0")
    args = ap.parse_args(argv)
    cfg = portfolio()
    if not cfg.get(args.block):
        ap.error(f"no `{args.block}` block in the portfolio: the package is not fixed yet")
    cfg = {**cfg, "final": cfg[args.block]}
    todo = jobs(cfg)
    if args.list:
        for key in dict.fromkeys((j[0], j[1], (j[4] or {}).get("tag", ""), j[3]) for j in todo):
            print(*key)
        print(f"{len(todo)} runs")
        return 0
    plan = plan_path(cfg)
    if not plan.exists() or not registered(plan.read_text("utf-8")):
        ap.error(f"{plan.name} is not REGISTERED: the held-out seeds stay closed")
    rows = run_batch(todo, args.out.resolve(), args.jobs)
    return 1 if any("error" in r for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
