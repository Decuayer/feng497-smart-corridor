"""Green-wave variants v1.0 on the twin (Phase 5): one factor at a time.

    python -m corridor_ai.reporting.greenwave_v1_0 select --jobs 6     # training seeds 2000-2009
    python -m corridor_ai.reporting.greenwave_v1_0 heldout --jobs 6    # held-out 1000-1009
    python -m corridor_ai.reporting.greenwave_v1_0 ceiling --jobs 6    # empty-corridor bound

Every variant changes ONE setting of ai/configs/emergency.yaml against the reference (Webster
base controller, 10 EVs per run, paired runs without preemption). ``select`` runs all variants
on the training seeds; a variant is kept if its median EV-transit improvement beats the
reference there. ``heldout`` runs the reference, the kept variants and their combination on the
held-out seeds (scales 1.0 and 1.5). Nothing is chosen on held-out seeds. All variants are
reported, kept or not. ``ceiling`` runs the combined variant on a near-empty network (demand
x0.01) on the held-out seeds: the EV transit there is what no signal strategy can beat, so
1 - (empty, with green wave) / (normal demand, without) is the most this route allows.
Shards: ai/runs/emergency/izmir_twin_v1/gw_v1_0/... (gitignored).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from corridor_ai.common.paths import RUNS_DIR

FIXTURE = "izmir_twin_v1"
ROOT = RUNS_DIR / "emergency" / FIXTURE / "gw_v1_0"
TRAIN_SEEDS = list(range(2000, 2010))
EVAL_SEEDS = list(range(1000, 1010))
BASE_CONFIG = ["ai/configs/emergency.yaml"]
# label -> (extra config files, --set overrides, description)
VARIANTS: dict[str, tuple[list[str], list[str], str]] = {
    "reference": ([], [], "look-ahead 2, controlled lights, hold <= 90 s, no spillback guard"),
    "eta_lead_4": ([], ["emergency.lookahead=4"], "ETA lead: look-ahead 4 intersections"),
    "eta_margin_6": ([], ["emergency.margin_s=6.0"], "ETA lead: 6 s safety margin (3 s)"),
    "preclear_all_11": ([], ["emergency.preempt_lights=corridor"],
                        "pre-clear all 11 lights of the route"),
    "flush_long": ([], ["emergency.max_hold_s=120"], "queue flush: hold budget 120 s (90 s)"),
    "spillback_guard": ([], ["emergency.spillback_guard=true"], "spillback guard on"),
    "drivers_yield": (["ai/configs/emergency_yield.yaml"], [], "other drivers yield to EVs"),
}  # fmt: skip


def _shard(label: str, extra: list[str], sets: list[str], seed: int, scale: float,
           step: str) -> Path:  # fmt: skip
    name = f"gw_v1_0/{step}/{label}/s{scale:g}_{seed}"
    out = RUNS_DIR / "emergency" / FIXTURE / name
    if (out / "summary.json").exists() or (out / "summary.md").exists():
        return out
    cmd = [sys.executable, "-m", "corridor_ai.emergency.evaluate", "--config", *BASE_CONFIG,
           *extra, "--fixture", FIXTURE, "--controllers", "webster", "--seeds", str(seed),
           "--scales", f"{scale:g}", "--name", name]  # fmt: skip
    if sets:
        cmd += ["--set", *sets]
    log = ROOT / "logs" / f"{step}_{label}_{scale:g}_{seed}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w") as fh:
        subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, check=True)
    return out


def _merge(step: str, label: str, extra: list[str], sets: list[str]) -> dict:
    shards = sorted((ROOT / step / label).glob("s*_*"))
    name = f"gw_v1_0/{step}/{label}_merged"
    cmd = [sys.executable, "-m", "corridor_ai.emergency.evaluate", "--config", *BASE_CONFIG,
           *extra, "--fixture", FIXTURE, "--merge", *map(str, shards), "--name", name,
           *(["--set", *sets] if sets else [])]  # fmt: skip
    # the overrides only label the merged summary; the numbers come from the shards
    subprocess.run(cmd, check=True, capture_output=True)
    out = RUNS_DIR / "emergency" / FIXTURE / name
    return {"dir": str(out), "summary": str(out / "summary.md")}


def _run(step: str, variants: dict, seeds: list[int], scales: list[float], jobs: int) -> None:
    tasks = [(lab, *variants[lab][:2], seed, sc) for lab in variants for sc in scales
             for seed in seeds]  # fmt: skip
    print(f"{step}: {len(tasks)} paired runs, {jobs} jobs", flush=True)
    with ThreadPoolExecutor(jobs) as pool:
        for i, _ in enumerate(pool.map(lambda t: _shard(*t, step), tasks), 1):
            if i % 10 == 0 or i == len(tasks):
                print(f"  {i}/{len(tasks)}", flush=True)


def _improvement(merged_dir: str) -> tuple[float, float]:
    """Median EV-transit improvement and share of releases recovered within 180 s."""
    import pandas as pd

    ev = pd.read_csv(Path(merged_dir) / "ev_trips.csv", comment="#")
    ev = ev[ev.vtype == "emergency"]
    base = ev[ev.run == "base"].duration_s.median()
    pre = ev[ev.run != "base"].duration_s.median()
    rec = pd.read_csv(Path(merged_dir) / "recoveries.csv", comment="#")
    ok = ((rec.recovery_s <= 180) & ~rec.censored.astype(bool)).sum()
    return 1 - pre / base, ok / max(1, (~rec.censored.astype(bool)).sum())


# Selection rule on the training seeds (decided before the held-out runs). A variant is kept when
# it raises the median improvement by at least 0.5 points over the reference and still recovers
# at least 90 % of the releases within 180 s. drivers_yield is never kept: it changes the
# drivers, not the controller, so its baseline differs (reported as a sensitivity).
MIN_GAIN, MIN_RECOVERED = 0.005, 0.90
EMPTY_SCALE = 0.01  # ASSUMPTION: x0.01 of the demand stands for an empty corridor


def select_kept(merged: dict) -> dict:
    ref, _ = _improvement(merged["reference"]["dir"])
    rows, kept = {}, []
    for lab, m in merged.items():
        imp, rec = _improvement(m["dir"])
        rows[lab] = {"improvement_median": round(imp, 4), "recovered_180s": round(rec, 4)}
        if (
            lab not in ("reference", "drivers_yield")
            and imp - ref >= MIN_GAIN
            and rec >= MIN_RECOVERED
        ):
            kept.append(lab)
    return {"rule": f"gain >= {MIN_GAIN:.3f} over reference and recovered >= {MIN_RECOVERED:.0%}; "
                    "drivers_yield excluded (changes drivers, not the controller)",
            "seeds": TRAIN_SEEDS, "variants": rows, "kept": kept}  # fmt: skip


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("step", choices=("select", "heldout", "ceiling"))
    ap.add_argument("--merge-only", action="store_true", help="merge existing runs, run nothing")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 8))
    ap.add_argument(
        "--keep",
        nargs="*",
        default=None,
        help="heldout: variants kept by `select` (read from select.json if absent)",
    )
    args = ap.parse_args(argv)
    ROOT.mkdir(parents=True, exist_ok=True)
    if args.step == "select":
        if not args.merge_only:
            _run("select", VARIANTS, TRAIN_SEEDS, [1.0], args.jobs)
        merged = {lab: _merge("select", lab, *VARIANTS[lab][:2]) for lab in VARIANTS}
        (ROOT / "select.json").write_text(json.dumps(merged, indent=1))
        kept = select_kept(merged)
        (ROOT / "kept.json").write_text(json.dumps(kept, indent=1))
        print(json.dumps(kept, indent=1))
        return
    if args.step == "ceiling":
        keep = json.loads((ROOT / "kept.json").read_text())["kept"]
        extra = sorted({c for k in keep for c in VARIANTS[k][0]})
        sets = [s for k in keep for s in VARIANTS[k][1]]
        if not args.merge_only:
            _run("ceiling", {"combined": (extra, sets, "")}, EVAL_SEEDS, [EMPTY_SCALE], args.jobs)
        m = _merge("ceiling", "combined", extra, sets)
        import pandas as pd

        ev = pd.read_csv(Path(m["dir"]) / "ev_trips.csv", comment="#")
        ev = ev[ev.vtype == "emergency"]
        out = {"scale": EMPTY_SCALE, "seeds": EVAL_SEEDS, "variant": "combined", "kept": keep,
               "evs": int((ev.run != "base").sum()),
               "empty_without_median_s": float(ev[ev.run == "base"].duration_s.median()),
               "empty_with_median_s": float(ev[ev.run != "base"].duration_s.median()),
               "merged": m}  # fmt: skip
        (ROOT / "ceiling.json").write_text(json.dumps(out, indent=1))
        print(json.dumps(out, indent=1))
        return
    keep = args.keep
    if keep is None:
        keep = json.loads((ROOT / "kept.json").read_text())["kept"]
    chosen = {lab: VARIANTS[lab] for lab in ["reference", *keep]}
    if len(keep) > 1:
        extra = sorted({c for k in keep for c in VARIANTS[k][0]})
        sets = [s for k in keep for s in VARIANTS[k][1]]
        chosen["combined"] = (extra, sets, "all kept variants together")
    if not args.merge_only:
        _run("heldout", chosen, EVAL_SEEDS, [1.0, 1.5], args.jobs)
    merged = {lab: _merge("heldout", lab, *chosen[lab][:2]) for lab in chosen}
    (ROOT / "heldout.json").write_text(json.dumps({"variants": {k: v[2] for k, v in
                                                                chosen.items()},
                                                   "merged": merged}, indent=1))  # fmt: skip
    print(json.dumps(merged, indent=1))


if __name__ == "__main__":
    main()
