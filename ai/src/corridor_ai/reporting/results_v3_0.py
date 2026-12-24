"""Results v3.0: the registered evaluation of docs/delivery/evaluation_plan_v3.md (SIMULATION).

    python -m corridor_ai.reporting.results_v3_0 --runs RUNS_DIR/runs.jsonl --out ai/reports/results_v3.0

Two Holm families per metric, as registered: every strategy on the primary scenarios, and every
strategy on the others, both against B0. Written before the runs; every number in REPORT.md comes
from the run rows.
"""

# ruff: noqa: E501  (report prose)

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from corridor_ai.congestion import stats as S
from corridor_ai.congestion.evaluate import portfolio
from corridor_ai.reporting import results_v2_0 as V2
from corridor_ai.reporting.results_v2_0_report import change, md, num, p_text

NAMES = {"b0": "B0 today's plans (assumed)", "b1": "B1 re-timed fixed plans", "s1_acyclic": "S1 max-pressure",
         "s1_fair": "S1-fair", "s3_select": "S3-select (learned choice of lights)"}  # fmt: skip
SCENARIOS = {"am_peak_100": "Morning peak (counted)", "pm_normal": "Evening peak (factor 0.851)",
             "am_peak_100_planfree": "Morning, demand not fitted to today's plans",
             "pm_peak_100_planfree": "Evening overload, demand not fitted to today's plans",
             "pm_peak_100": "Evening overload (factor 1.14)", "pm_peak_110": "Evening overload +10 %",
             "pm_incident": "Evening overload with an incident", "offpeak": "Off-peak"}  # fmt: skip
VARIANTS = {
    "wave": "wave of v2.0",
    "tuned": "tuned wave",
    "tuned_fast": "tuned wave, fastest route",
}
METRICS = ("delay", "delay_per_vehicle", "side_street", "pilot_delay", "throughput", "speed", "co2", "fuel", "bus",
           "max_queue", "teleports")  # fmt: skip


def families(rows: list[S.Row], metric: S.Metric, primary: list[str]) -> dict[str, dict[str, Any]]:
    """scenario -> strategy -> comparison with B0, Holm-corrected inside its own family."""
    first = [r for r in rows if r["scenario"] in primary]
    second = [r for r in rows if r["scenario"] not in primary]
    out: dict[str, dict[str, Any]] = {}
    for part in (first, second):
        if part:
            out |= S.compare(part, metric, ("b0",))["b0"]
    return out


def learned(
    rows: list[S.Row], metric: S.Metric, primary: list[str], package: str
) -> list[dict[str, Any]]:
    """Question 4: the learned choice against B1 and against the package it is built from."""
    seeds = S.by_seed(rows, metric.get)
    out = [{"scenario": sc, "against": st, "change": S.paired(seeds[sc, st], seeds[sc, "s3_select"])}
           for sc in primary for st in ("b1", package) if (sc, "s3_select") in seeds]  # fmt: skip
    p = S.holm({i: e["change"]["p"] for i, e in enumerate(out)})
    for i, e in enumerate(out):
        e["change"]["p_holm"] = p[i]
        e["change"]["verdict"] = S.verdict(e["change"], metric.better)
    return out


def ambulance_price(
    rows: list[S.Row], metric: S.Metric
) -> dict[tuple[str, str, str], dict[str, Any]]:
    """(scenario, strategy, variant) -> total delay of all traffic against the same route without a wave."""
    runs = {
        (r["scenario"], r["strategy"], r["tag"].removeprefix("ev_"), r["seed"]): metric.get(r)
        for r in rows
    }
    out = {}
    for sc, st, v in sorted({k[:3] for k in runs}):
        if v.startswith(("none", "ceiling")):
            continue
        base = "none_fast" if v.endswith("_fast") else "none"
        seeds = [k[3] for k in runs if k[:3] == (sc, st, v)]
        out[sc, st, v] = S.paired(
            {s: runs[sc, st, base, s] for s in seeds}, {s: runs[sc, st, v, s] for s in seeds}
        )
    return out


def build(runs: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    f = cfg["final_v3"]
    groups = V2.load(runs, tuple(f["seeds"]))
    metrics = S.metrics(cfg["mfd"]["critical_vehicles"])
    rows, every = groups["strategies"], [r for g in groups.values() for r in g]
    means = {k: {sc: {} for sc in f["scenarios"]} for k in METRICS}
    for k in METRICS:
        for (sc, st), v in S.by_seed(rows, metrics[k].get).items():
            means[k][sc][st] = S.mean_ci(v.values())
    emergency = V2.emergency(groups["emergency"]) if "emergency" in groups else []
    price = ambulance_price(groups["emergency"], metrics["delay"]) if emergency else {}
    for e in emergency:
        e["delay_all_traffic"] = price[e["scenario"], e["strategy"], e["variant"]]
    unsafe = sorted({r["strategy"] for r in every if r["safety_violations"]})
    return {
        "meta": {
            "title": "Results v3.0", "source": "SUMO digital twin izmir_twin_v2 (simulation)",
            "seeds": f["seeds"], "runs": len(every), "primary": f["primary"], "package": f["package"],
        },
        "metrics": {k: {"label": metrics[k].label, "unit": metrics[k].unit} for k in METRICS},
        "means": means,
        "vs_b0": {k: families(rows, metrics[k], f["primary"]) for k in METRICS},
        "learned": learned(rows, metrics["delay"], f["primary"], f["package"]),
        "robustness": V2.robustness(groups, f["package"], metrics["delay"], f["primary"][0])
        if "robustness" in groups else [],
        "emergency": emergency,
        "safety_violations": sum(r["safety_violations"] for r in every), "disqualified": unsafe,
    }  # fmt: skip


def report(res: dict[str, Any], notes: str = "") -> str:
    def fig(stem: str) -> list[str]:
        return [f"![{stem}](figures/{stem}.png)", ""]

    m, vs, mean = res["meta"], res["vs_b0"], res["means"]
    strategies = [s for s in NAMES if s in mean["delay"][m["primary"][0]]]
    tested = [s for s in strategies if s != "b0"]
    L = [f"# {m['title']}", "",
         f"**Simulation only.** {m['source']}. {m['runs']} runs, held-out seeds {m['seeds'][0]}–{m['seeds'][-1]}, "
         "[registered plan](../../../docs/delivery/evaluation_plan_v3.md). ± is a 95 % confidence interval. "
         "**Bold** changes are clear after Holm's correction (p < 0.05); all others are \"no clear difference\".", "",
         "## Total delay against today's plans (primary question)", "",
         md(["Strategy", *(SCENARIOS[s] for s in m["primary"])],
            [[NAMES[st], *(f"{change(vs['delay'][sc][st])}, p {p_text(vs['delay'][sc][st]['p_holm'])}" for sc in m["primary"])] for st in tested]), "",
         "## The other scenarios", "",
         md(["Strategy", *(SCENARIOS[s] for s in mean["delay"] if s not in m["primary"])],
            [[NAMES[st], *(change(vs["delay"][sc][st]) for sc in mean["delay"] if sc not in m["primary"])] for st in tested]), "",
         *fig("v3_0_scenarios"),
         "## What it costs, and what else changes", "", *fig("v3_0_gain_and_price")]  # fmt: skip
    for sc in m["primary"]:
        L += [f"### {SCENARIOS[sc]}", "",
              md(["Metric", *(NAMES[s] for s in strategies)],
                 [[f"{v['label']} ({v['unit']})" if v["unit"] else v["label"],
                   *(num(mean[k][sc][s]["mean"]) + ("" if s == "b0" else f" ({change(vs[k][sc][s])})") for s in strategies)]
                  for k, v in res["metrics"].items()]), ""]  # fmt: skip
    if res["learned"]:
        L += ["## Does the learned choice of lights beat what it is built from?", "",
              "Total delay of S3-select against B1 and against max-pressure, same seeds, Holm's correction over these rows.", "",
              md(["Scenario", "Against", "Change"],
                 [[SCENARIOS[e["scenario"]], NAMES[e["against"]], change(e["change"])] for e in res["learned"]]), ""]  # fmt: skip
    if res["emergency"]:
        L += ["## Ambulance", "",
              "The change is against no green wave **on the same route**. The column _against today_ also contains the choice of a "
              "faster route, where there is one; it is not credited to the green wave. The last column is the price for "
              "the other traffic, against the same route without a wave (interval without Holm's correction).", "", *fig("v3_0_ambulance"),
              md(["Scenario", "Signals", "Variant", "Without (s)", "With (s)", "Change", "Possible", "Share", "≥ 50 %?", "Against today, all together", "Delay of all traffic"],
                 [[SCENARIOS.get(e["scenario"], e["scenario"]), NAMES[e["strategy"]], VARIANTS.get(e["variant"], e["variant"]), num(e["base_s"], 0), num(e["time_s"], 0),
                   change(e["change"]), f"{num(e['ceiling_pct'], 0)} %", f"{num(e['share_of_ceiling_pct'], 0)} %",
                   "yes" if e["target_met"] else "no", change(e["vs_today"]),
                   f"{e['delay_all_traffic']['pct']:+.1f} % ± {e['delay_all_traffic']['pct_ci95']:.1f}"] for e in res["emergency"]]), ""]  # fmt: skip
    if res["robustness"]:
        L += ["## Robustness", "",
              md(["Case", "vs B0", "vs B1", "vs itself undisturbed"],
                 [[e["case"], change(e["vs_b0"]), change(e["vs_b1"]), change(e["vs_normal"])] for e in res["robustness"]]), ""]  # fmt: skip
    L += [f"Signal safety violations: **{num(res['safety_violations'], 0)}** in {m['runs']} runs."
          + (f" Disqualified: {', '.join(res['disqualified'])}." if res["disqualified"] else ""), ""]  # fmt: skip
    return "\n".join(L + ([notes.strip(), ""] if notes else []))


def write(res: dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(
        json.dumps(V2.compact(res), indent=1, ensure_ascii=False, allow_nan=False) + "\n", "utf-8"
    )
    with (out / "strategies.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["metric", "unit", "scenario", "strategy", "mean", "ci95", "change_pct", "change_ci95_pct", "p_holm", "verdict"])  # fmt: skip
        for k, scens in res["means"].items():
            for sc, strats in scens.items():
                for st, v in strats.items():
                    c = res["vs_b0"][k].get(sc, {}).get(st, {})
                    w.writerow([k, res["metrics"][k]["unit"], sc, st, v["mean"], v["ci95"],
                                *(c.get(x, "") for x in ("pct", "pct_ci95", "p_holm", "verdict"))])  # fmt: skip
    from corridor_ai.reporting.results_v3_0_figures import figures

    cap = figures(res, out / "figures") | figures(res, out / "figures", "tr")
    (out / "figures" / "captions.json").write_text(
        json.dumps(cap, indent=1, ensure_ascii=False) + "\n", "utf-8"
    )
    notes = out / "NOTES.md"
    (out / "REPORT.md").write_text(
        report(res, notes.read_text("utf-8") if notes.exists() else ""), "utf-8"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    write(build(args.runs, portfolio()), args.out)
    print(args.out / "REPORT.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
