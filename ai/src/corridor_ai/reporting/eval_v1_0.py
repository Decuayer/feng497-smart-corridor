"""Evaluation v1.0 on the digital twin izmir_twin_v1 (Phase 5 of the presentation plan).

Two steps, both resumable (finished rows are skipped):

1. ``sweep``: Webster saturation flow 1500-1900 veh/h/lane on the TRAINING seeds 0-4 of every
   scenario; the flow with the lowest mean waiting time is kept per scenario.
2. ``eval``: fixed-time, Webster (best flow), DQN and IPPO (three training seeds each) on the
   10 HELD-OUT seeds 1000-1009, 1 h after a 300 s warm-up, same SUMO seed and demand per pair.

    python -m corridor_ai.reporting.eval_v1_0 sweep --jobs 10
    python -m corridor_ai.reporting.eval_v1_0 eval --jobs 10
    python -m corridor_ai.reporting.eval_v1_0 summary

Rows go to ai/runs/eval/v1_0/{sweep,results}.csv (gitignored); ``summary`` writes summary.json
(means, 95 % CIs, paired t-tests and Wilcoxon tests against fixed-time and Webster), which the
report builder reads.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np

from corridor_ai.common.paths import RUNS_DIR

OUT = RUNS_DIR / "eval" / "v1_0"
CONFIG = "ai/configs/marl_ppo.yaml"
HORIZON_S = 3600
FLOWS = (1500.0, 1600.0, 1700.0, 1800.0, 1900.0)
TRAIN_SEEDS = tuple(range(5))
EVAL_SEEDS = tuple(range(1000, 1010))
# (label, fixture, demand scale)
SCENARIOS = [
    ("base_1.0", "izmir_twin_v1", 1.0),
    ("base_1.5", "izmir_twin_v1", 1.5),
    ("am_peak", "izmir_twin_v1_am_peak", 1.0),
    ("pm_peak", "izmir_twin_v1_pm_peak", 1.0),
    ("incident", "izmir_twin_v1_incident", 1.0),
]
# Camera-calibrated scenarios (ADR 0008) that simulation/ built from recorded Tekel sessions join
# the evaluation automatically: same controllers, seeds and protocol.
_TWIN_SCEN = Path(__file__).resolve().parents[4] / "simulation" / "scenarios" / "izmir_twin_v1"
SCENARIOS += [
    (d.name, f"izmir_twin_v1_{d.name}", 1.0)
    for d in sorted(_TWIN_SCEN.glob("camera_calibrated_*"))
    if (d / f"{d.name}.rou.xml.gz").exists()
]
CKPT = Path(__file__).resolve().parents[3] / "checkpoints"
POLICIES = {
    **{f"dqn_s{i}": CKPT / f"dqn/izmir_twin_v1/twin1_dqn_seed{i}/model_final.pt" for i in range(3)},
    **{
        f"ippo_s{i}": CKPT / f"ppo_ippo/izmir_twin_v1/twin1_ppo_seed{i}/model_final.pt"
        for i in range(3)
    },
}
GROUPS = {"dqn": ["dqn_s0", "dqn_s1", "dqn_s2"], "ippo": ["ippo_s0", "ippo_s1", "ippo_s2"]}
METRICS = (
    "mean_travel_time_s", "mean_waiting_time_s", "mean_stops", "co2_g_per_km",
    "fuel_l_per_100km", "min_per_3km", "trips", "arrived", "unfinished", "teleports",
    "not_inserted", "safety_violations",
)  # fmt: skip


def _cfg(fixture: str):
    from corridor_ai.common.config import load_experiment_config

    return load_experiment_config(
        CONFIG,
        overrides={"fixture": fixture, "sim.horizon_s": HORIZON_S, "sim.write_tripinfo": True},
    )


def _run(task: dict[str, Any]) -> dict[str, Any]:
    from corridor_ai.common.registry import load_fixture
    from corridor_ai.control.webster import WebsterParams
    from corridor_ai.marl.evaluate import run_plan_controller, run_policy

    keys = ("scenario", "fixture", "scale", "controller", "seed")
    scen, fixture, scale, ctrl, seed = (task[k] for k in keys)
    cfg, fx = _cfg(fixture), load_fixture(fixture)
    out = OUT / "sumo" / scen / ctrl / str(seed)
    if ctrl.startswith("webster"):
        params = dataclasses.replace(WebsterParams.from_config(),
                                     saturation_flow_vphpl=task["saturation_flow"])  # fmt: skip
        m = run_plan_controller(fx, cfg, "webster", seed, scale, out, webster_params=params)
    elif ctrl == "fixed_time":
        m = run_plan_controller(fx, cfg, "fixed_time", seed, scale, out)
    else:
        m = run_policy(fx, cfg, POLICIES[ctrl], seed, scale, out)
    row = {k: task[k] for k in ("scenario", "fixture", "scale", "controller", "seed")}
    row["saturation_flow"] = task.get("saturation_flow", "")
    row |= {k: float(m.get(k, 0.0)) for k in METRICS}
    for f in out.glob("*.xml"):  # SUMO outputs are large and never needed again
        f.unlink()
    return row


def _done(path: Path) -> tuple[list[dict], set]:
    if not path.exists():
        return [], set()
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return rows, {(r["scenario"], r["controller"], int(r["seed"])) for r in rows}


def _execute(tasks: list[dict], path: Path, jobs: int) -> None:
    _, done = _done(path)
    todo = [t for t in tasks if (t["scenario"], t["controller"], t["seed"]) not in done]
    print(f"{len(todo)} runs to do ({len(tasks) - len(todo)} done) -> {path}", flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    fields = ["scenario", "fixture", "scale", "controller", "seed", "saturation_flow", *METRICS]
    with open(path, "a", newline="", encoding="utf-8") as fh, ProcessPoolExecutor(jobs) as pool:
        w = csv.DictWriter(fh, fieldnames=fields)
        if new:
            w.writeheader()
        futures = {pool.submit(_run, t): t for t in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            row = fut.result()
            w.writerow(row)
            fh.flush()
            if i % 20 == 0 or i == len(todo):
                print(f"  {i}/{len(todo)}", flush=True)


def best_flows() -> dict[str, float]:
    rows, _ = _done(OUT / "sweep.csv")
    best: dict[str, float] = {}
    for scen, _, _ in SCENARIOS:
        means = {}
        for s in FLOWS:
            w = [float(r["mean_waiting_time_s"]) for r in rows
                 if r["scenario"] == scen and float(r["saturation_flow"]) == s]  # fmt: skip
            if len(w) == len(TRAIN_SEEDS):
                means[s] = float(np.mean(w))
        if means:
            best[scen] = min(means, key=means.get)
    return best


def sweep(jobs: int) -> None:
    tasks = [{"scenario": scen, "fixture": fx, "scale": sc, "controller": f"webster_s{s:g}",
              "saturation_flow": s, "seed": seed}
             for scen, fx, sc in SCENARIOS for s in FLOWS for seed in TRAIN_SEEDS]  # fmt: skip
    _execute(tasks, OUT / "sweep.csv", jobs)
    print("best saturation flow per scenario (training seeds):", best_flows())


def evaluate(jobs: int) -> None:
    best = best_flows()
    missing = [s for s, _, _ in SCENARIOS if s not in best]
    if missing:
        raise SystemExit(f"run the sweep first (missing: {missing})")
    absent = [str(p) for p in POLICIES.values() if not p.exists()]
    if absent:
        raise SystemExit(f"checkpoints missing: {absent}")
    tasks = []
    for scen, fx, sc in SCENARIOS:
        for seed in EVAL_SEEDS:
            base = {"scenario": scen, "fixture": fx, "scale": sc, "seed": seed}
            tasks.append(base | {"controller": "fixed_time"})
            tasks.append(base | {"controller": "webster", "saturation_flow": best[scen]})
            tasks += [base | {"controller": p} for p in POLICIES]
    _execute(tasks, OUT / "results.csv", jobs)


# ---- summary -------------------------------------------------------------------------------
def _ci(v: np.ndarray) -> float:
    from scipy import stats

    if len(v) < 2:
        return 0.0
    return float(stats.t.ppf(0.975, len(v) - 1) * v.std(ddof=1) / np.sqrt(len(v)))


def _paired(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    """a vs b on the same seeds: mean relative change of a (%), its 95 % CI, p-values."""
    from scipy import stats

    rel = 100 * (a / b - 1)
    out = {"rel_pct": float(rel.mean()), "rel_ci_pct": _ci(rel)}
    d = a - b
    if len(d) > 1 and np.any(d != 0):
        out["p_ttest"] = float(stats.ttest_rel(a, b).pvalue)
        out["p_wilcoxon"] = float(stats.wilcoxon(a, b).pvalue)
    return out


def summary() -> dict[str, Any]:
    rows, _ = _done(OUT / "results.csv")
    if not rows:
        raise SystemExit("no results yet")
    data: dict[str, dict[str, dict[int, dict]]] = {}
    for r in rows:
        data.setdefault(r["scenario"], {}).setdefault(r["controller"], {})[int(r["seed"])] = r
    for scen in data:  # group rows: per seed, the mean over the member policies
        for g, members in GROUPS.items():
            if all(m in data[scen] for m in members):
                seeds = set.intersection(*(set(data[scen][m]) for m in members))
                data[scen][g] = {
                    s: {k: np.mean([float(data[scen][m][s][k]) for m in members])
                        for k in METRICS} for s in seeds
                }  # fmt: skip
    out: dict[str, Any] = {
        "config": {"horizon_s": HORIZON_S, "warmup_s": int(_cfg("izmir_twin_v1").sim.warmup_s),
                   "eval_seeds": list(EVAL_SEEDS), "train_seeds_sweep": list(TRAIN_SEEDS),
                   "webster_saturation_flow": best_flows(),
                   "policies": {k: str(v.relative_to(CKPT.parent)) for k, v in POLICIES.items()},
                   "groups": GROUPS, "scenarios": SCENARIOS},
        "scenarios": {},
    }  # fmt: skip
    for scen, ctrls in data.items():
        res: dict[str, Any] = {}
        for ctrl, by_seed in ctrls.items():
            seeds = sorted(by_seed)
            res[ctrl] = {"n": len(seeds), "seeds": seeds}
            for k in METRICS:
                v = np.array([float(by_seed[s][k]) for s in seeds])
                res[ctrl][k] = {"mean": float(v.mean()), "ci95": _ci(v)}
            for ref in ("fixed_time", "webster"):
                if ref == ctrl or ref not in ctrls:
                    continue
                common = sorted(set(seeds) & set(ctrls[ref]))
                res[ctrl][f"vs_{ref}"] = {
                    k: _paired(np.array([float(by_seed[s][k]) for s in common]),
                               np.array([float(ctrls[ref][s][k]) for s in common]))
                    for k in ("mean_travel_time_s", "mean_waiting_time_s", "mean_stops",
                              "co2_g_per_km", "fuel_l_per_100km")
                }  # fmt: skip
        out["scenarios"][scen] = res
    (OUT / "summary.json").write_text(json.dumps(out, indent=1), "utf-8")
    print(f"summary: {OUT / 'summary.json'}")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("step", choices=("sweep", "eval", "summary", "all"))
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    args = ap.parse_args(argv)
    if args.step in ("sweep", "all"):
        sweep(args.jobs)
    if args.step in ("eval", "all"):
        evaluate(args.jobs)
    if args.step in ("summary", "all"):
        summary()


if __name__ == "__main__":
    main()
