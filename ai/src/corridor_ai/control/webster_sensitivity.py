"""Webster saturation-flow sensitivity (1500-1900 veh/h/lane) on the placeholder fixtures.

    python -m corridor_ai.control.webster_sensitivity --jobs 10      # ~3 min

The Webster baseline assumes s = 1800 veh/h/lane (ASSUMPTION until Ayça Avcı
provides calibrated values). This sweep re-runs Webster for each s on the 301b
evaluation scenarios (same config, 10 held-out seeds, same scales) and compares
it with fixed-time and DQN from the 301b results (``ai/runs/eval/<fixture>/
301b_final/results.csv``; not re-run). s = 1800 is re-run as a reproducibility
check against the 301b Webster rows.

Default grid: toy_corridor at demand 1.0 and 1.5; osm_corridor at 0.7 and 1.0
(1.5 on OSM is an oversaturated stress case where rankings are not meaningful).

Outputs (ai/runs/eval/webster_sensitivity/): results.csv (one row per run,
with the mean Webster cycle), summary.md (mean waiting ± 95 % CI per s, the
best s, and DQN vs fixed-time and vs the best Webster with paired Wilcoxon tests).
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import os
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import numpy as np
from scipy import stats as sstats

from corridor_ai.common.paths import RUNS_DIR

GRID = {"toy_corridor": (1.0, 1.5), "osm_corridor": (0.7, 1.0)}
FLOWS = (1500.0, 1600.0, 1700.0, 1800.0, 1900.0)
SEEDS = tuple(range(1000, 1010))
CONFIG = "ai/configs/marl_ppo.yaml"  # the 301b evaluation config (horizon 1800 s)


def _run(task: tuple[str, float, float, int, Path]) -> dict[str, Any]:
    from corridor_ai.common.config import load_experiment_config
    from corridor_ai.common.registry import load_fixture
    from corridor_ai.control.webster import WebsterParams
    from corridor_ai.marl.evaluate import run_plan_controller

    fixture, s, scale, seed, out = task
    cfg = load_experiment_config(CONFIG, overrides={"fixture": fixture})
    params = dataclasses.replace(WebsterParams.from_config(), saturation_flow_vphpl=s)
    log: dict = {}
    m = run_plan_controller(load_fixture(fixture), cfg, "webster", seed, scale,
                            out / fixture / f"s{s:g}", log, webster_params=params)  # fmt: skip
    plans = next(iter(log.values()))
    cycles = [p["C_s"] for p in plans.values() if "C_s" in p]
    return {"fixture": fixture, "controller": f"webster_s{s:g}", "saturation_flow": s,
            "scale": scale, "seed": seed,
            "mean_waiting_time_s": float(m["mean_waiting_time_s"]),
            "mean_travel_time_s": float(m["mean_travel_time_s"]),
            "arrived": float(m["arrived"]), "mean_cycle_s": float(np.mean(cycles)),
            "safety_violations": float(m["safety_violations"]),
            "drift_mismatches": float(m["drift_mismatches"])}  # fmt: skip


def reference_rows(fixture: str) -> list[dict[str, Any]]:
    """fixed_time, webster (s = 1800) and dqn_s0 rows of the 301b evaluation."""
    path = RUNS_DIR / "eval" / fixture / "301b_final" / "results.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(line for line in fh if not line.startswith("#")))
    keep = {"fixed_time", "webster", "dqn_s0"}
    return [{"fixture": r["fixture"], "controller": r["controller"], "scale": float(r["scale"]),
             "seed": int(r["seed"]), "mean_waiting_time_s": float(r["mean_waiting_time_s"]),
             "mean_travel_time_s": float(r["mean_travel_time_s"])}
            for r in rows if r["controller"] in keep]  # fmt: skip


def _ci(v: np.ndarray) -> float:
    if len(v) < 2:
        return 0.0
    return float(sstats.t.ppf(0.975, len(v) - 1) * v.std(ddof=1) / np.sqrt(len(v)))


def summarise(rows: list[dict], refs: dict[str, list[dict]], flows, grid) -> tuple[str, dict]:
    def series(fx, scale, ctrl, src):
        r = sorted((x for x in src if x["fixture"] == fx and x["scale"] == scale
                    and x["controller"] == ctrl), key=lambda x: x["seed"])  # fmt: skip
        return np.array([x["mean_waiting_time_s"] for x in r]), [x["seed"] for x in r]

    lines = ["# Webster saturation-flow sensitivity", "",
             "> **Relative improvement on a placeholder fixture, not the real digital twin.** "
             "Mean waiting time per vehicle (s) ± 95 % CI over 10 held-out seeds (1000–1009), "
             "1800 s after a 300 s warm-up. Fixed-time and DQN from the 301b evaluation.",
             ""]  # fmt: skip
    best: dict[str, Any] = {}
    for fx, scales in grid.items():
        for scale in scales:
            ft, _ = series(fx, scale, "fixed_time", refs.get(fx, []))
            dqn, _ = series(fx, scale, "dqn_s0", refs.get(fx, []))
            old, _ = series(fx, scale, "webster", refs.get(fx, []))
            lines += [f"## {fx}, demand {scale:g}", "",
                      "| Saturation flow (veh/h/lane) | Waiting (s) | Δ vs fixed-time "
                      "| Mean cycle (s) |",
                      "|---|---|---|---|"]  # fmt: skip
            means = {}
            for s in flows:
                w, _ = series(fx, scale, f"webster_s{s:g}", rows)
                if not len(w):
                    continue
                cyc = np.mean([x["mean_cycle_s"] for x in rows if x["fixture"] == fx
                               and x["scale"] == scale and x["saturation_flow"] == s])  # fmt: skip
                means[s] = (w, cyc)
                d = f"{100 * (w.mean() / ft.mean() - 1):+.1f} %" if len(ft) else "–"
                lines.append(f"| {s:g}{' (current)' if s == 1800 else ''} | {w.mean():.1f} ± "
                             f"{_ci(w):.1f} | {d} | {cyc:.0f} |")  # fmt: skip
            if len(ft):
                lines.append(f"| fixed-time | {ft.mean():.1f} ± {_ci(ft):.1f} | – | – |")
            if len(dqn):
                lines.append(f"| DQN (301b) | {dqn.mean():.1f} ± {_ci(dqn):.1f} | "
                             f"{100 * (dqn.mean() / ft.mean() - 1):+.1f} % | – |")  # fmt: skip
            if not means:
                continue
            s_best = min(means, key=lambda s: means[s][0].mean())
            wb = means[s_best][0]
            key = f"{fx}@{scale:g}"
            avg = [m[0].mean() for m in means.values()]
            best[key] = {"best_s": s_best, "best_waiting": float(wb.mean()),
                         "s1800_waiting": float(means.get(1800.0, (wb,))[0].mean()),
                         "spread_pct": float(100 * (max(avg) / min(avg) - 1))}  # fmt: skip
            notes = [f"Best s = **{s_best:g}**; spread over the sweep "
                     f"{best[key]['spread_pct']:.0f} % in mean waiting."]  # fmt: skip
            if len(ft) == len(wb):
                p = sstats.wilcoxon(wb, ft).pvalue if np.any(wb != ft) else 1.0
                notes.append("Best Webster vs fixed-time: "
                             f"{100 * (wb.mean() / ft.mean() - 1):+.1f} % "
                             f"(p = {p:.4f}).")  # fmt: skip
                best[key]["best_vs_fixed_pct"] = float(100 * (wb.mean() / ft.mean() - 1))
                best[key]["best_vs_fixed_p"] = float(p)
            if len(dqn) == len(wb):
                p = sstats.wilcoxon(dqn, wb).pvalue if np.any(dqn != wb) else 1.0
                notes.append(f"DQN vs best Webster: {100 * (dqn.mean() / wb.mean() - 1):+.1f} % "
                             f"(p = {p:.4f}).")  # fmt: skip
                best[key]["dqn_vs_best_pct"] = float(100 * (dqn.mean() / wb.mean() - 1))
                best[key]["dqn_vs_best_p"] = float(p)
            if len(old) and 1800.0 in means:
                diff = float(np.max(np.abs(np.sort(old) - np.sort(means[1800.0][0]))))
                notes.append(f"Reproducibility: s = 1800 vs the 301b Webster rows, max |Δ| = "
                             f"{diff:.3f} s.")  # fmt: skip
                best[key]["repro_max_abs_diff_s"] = diff
            lines += [""] + [f"- {n}" for n in notes] + [""]
    viol = sum(r["safety_violations"] + r["drift_mismatches"] for r in rows)
    lines.append(f"Safety: {viol:.0f} violations / drift in {len(rows)} Webster runs.")
    lines.append("Paired Wilcoxon signed-rank tests over the 10 seeds "
                 "(smallest possible p = 0.0020).")
    return "\n".join(lines) + "\n", best


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--flows", type=float, nargs="+", default=list(FLOWS))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--fixtures", nargs="+", default=list(GRID))
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", type=Path, default=RUNS_DIR / "eval" / "webster_sensitivity")
    args = ap.parse_args(argv)
    grid = {fx: GRID[fx] for fx in args.fixtures}
    tasks = [(fx, s, sc, seed, args.out / "sumo") for fx, scales in grid.items()
             for sc in scales for s in args.flows for seed in args.seeds]  # fmt: skip
    print(f"{len(tasks)} Webster runs on {args.jobs} workers")
    with ProcessPoolExecutor(args.jobs, mp_context=get_context("spawn")) as pool:
        rows = list(pool.map(_run, tasks, chunksize=2))
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "results.csv", "w", newline="", encoding="utf-8") as fh:
        fh.write("# Relative improvement on a placeholder fixture, not the real digital twin.\n")
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    refs = {fx: reference_rows(fx) for fx in grid}
    text, best = summarise(rows, refs, args.flows, grid)
    (args.out / "summary.md").write_text(text, "utf-8")
    import json

    (args.out / "best.json").write_text(json.dumps(best, indent=1), "utf-8")
    print(text)
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
