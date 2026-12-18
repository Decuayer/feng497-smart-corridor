"""Build results v1.0 (digital twin izmir_twin_v1) from measured run outputs.

    python -m corridor_ai.reporting.results_v1_0 [--eval-dir DIR] [--gw-dir DIR] [--out DIR]

Reads only finished runs: the controller evaluation of reporting.eval_v1_0 (summary.json,
results.csv, sweep.csv), the held-out green-wave runs of reporting.greenwave_v1_0, and the edge
detection benchmark. Starts no simulation. Writes ai/reports/results_v1.0/{REPORT.md,
results.json, figures/*.png|svg, tables/*.csv}; results.json is what the dashboard's Results tab
shows (scripts/demo.sh copies it).

Scorecard rule (fixed before the numbers were read): a KPI is **met** when the measured change
reaches the proposal's target change, **partial** when it goes the right way and the paired
Wilcoxon test over the 10 held-out seeds gives p < 0.05, **not met** otherwise, and **pending**
when it cannot be measured here (owner named). The primary AI is DQN, the demo's default
controller (ASSUMPTION: chosen before the evaluation); IPPO is reported next to it. Each AI row
is the mean of its three training seeds per held-out seed, so no policy seed is picked.
"""

# ruff: noqa: E501  (report prose)

from __future__ import annotations

import argparse
import io
import json
import textwrap
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from corridor_ai.common.paths import AI_DIR, REPO_ROOT, RUNS_DIR

EVAL_DIR = RUNS_DIR / "eval" / "v1_0"
GW_DIR = RUNS_DIR / "emergency" / "izmir_twin_v1" / "gw_v1_0"
OUT_DIR = AI_DIR / "reports" / "results_v1.0"
SCEN_ROOT = REPO_ROOT / "simulation" / "scenarios" / "izmir_twin_v1"
BENCH = REPO_ROOT / "edge" / "reports" / "detection" / "benchmark.json"

PEAK = "am_peak"  # the proposal's travel-time KPI is a peak-hour KPI
PRIMARY, SECOND = "dqn", "ippo"
CONTROLLERS = ["fixed_time", "webster", "dqn", "ippo"]
NAMES = {"fixed_time": "Fixed-time", "webster": "Webster", "dqn": "DQN", "ippo": "IPPO"}
SCEN_NAMES = {
    "base_1.0": "Base demand ×1.0",
    "base_1.5": "Base demand ×1.5",
    "am_peak": "Morning peak (IZUM)",
    "pm_peak": "Evening peak (IZUM)",
    "incident": "Incident (lane blocked)",
}
METRICS = {
    "mean_travel_time_s": ("Travel time", "s / vehicle"),
    "min_per_3km": ("Travel time per 3 km", "min"),
    "mean_waiting_time_s": ("Waiting time", "s / vehicle"),
    "mean_stops": ("Stops", "per vehicle"),
    "co2_g_per_km": ("CO₂", "g / km"),
    "fuel_l_per_100km": ("Fuel", "l / 100 km"),
}
# Proposal targets (README "KPI targets"): baseline -> target, as a relative change.
TARGETS = {
    "mean_travel_time_s": ("Average travel time (peak)", 24.5, 17.0, "min"),
    "mean_waiting_time_s": ("Intersection waiting time", 85.0, 55.0, "s"),
    "co2_g_per_km": ("CO₂ emissions", 185.0, 148.0, "g/km"),
}
EV_TARGET = ("Emergency transit over 3 km", 12.0, 4.5, "min")
ALPHA = 0.05


def _status(rel_pct: float, target_pct: float, p: float | None) -> str:
    if rel_pct <= target_pct:
        return "met"
    if rel_pct < 0 and p is not None and p < ALPHA:
        return "partial"
    return "not_met"


def _fmt_p(p: float | None) -> str:
    if p is None:
        return "n/a"
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


# ---- green wave ------------------------------------------------------------------------------
def ceiling(gw_dir: Path, gw: list[dict]) -> dict[str, Any] | None:
    """Empty-corridor bound of the green wave (greenwave_v1_0 ceiling): per demand scale, the
    most any signal strategy could save against that scale's no-preemption transit."""
    f = gw_dir / "ceiling.json"
    if not f.exists() or not gw:
        return None
    c = json.loads(f.read_text())
    bases = {g["scale"]: g["base_median_s"] for g in gw if g["variant"] == "reference"}
    return {"empty_with_median_s": c["empty_with_median_s"],
            "empty_without_median_s": c["empty_without_median_s"], "evs": c["evs"],
            "scale": c["scale"], "seeds": c["seeds"],
            "max_saving_pct": {f"{s:g}": round(100 * (1 - c["empty_with_median_s"] / b), 1)
                               for s, b in sorted(bases.items())}}  # fmt: skip


def camera_sessions(scenarios: list[str], root: Path = SCEN_ROOT) -> list[dict[str, Any]]:
    """Calibration of each evaluated camera scenario (simulation/tools/corridor_twin camera):
    GEH per twin edge over the seeds and the share of entering demand the camera sets."""
    out = []
    for s in scenarios:
        f = root / s / "calibration.json"
        if not s.startswith("camera_calibrated_") or not f.exists():
            continue
        c = json.loads(f.read_text())
        edges = {}
        for e, info in c["edges"].items():
            rows = [r for r in c["rows"] if r["edge"] == e]
            edges[e] = {
                "measured_mean_vph": info["measured_mean_vph"],
                "model_mean_vph": round(sum(r["model_vph"] for r in rows) / len(rows), 1),
                "geh_below_5": sum(r["geh_target"] < 5 for r in rows),
                "bins": len(rows),
            }
        out.append({
            "scenario": s, "session": c["session"], "start_local": c["start_local"],
            "bins": len({r["bin"] for r in c["rows"]}), "filled_bins": c["filled_bins"],
            "seeds": c["seeds"], "geh_share_below_5": c["geh_share_below_5_vs_target"],
            "share_of_entering_demand": c["share_of_entering_demand_observed"], "edges": edges,
        })  # fmt: skip
    return out


def greenwave(gw_dir: Path) -> list[dict[str, Any]]:
    """Per kept variant and demand scale: EV transit with and without the green wave (held-out)."""
    from scipy import stats

    meta = json.loads((gw_dir / "heldout.json").read_text())
    rows = []
    for variant, desc in meta["variants"].items():
        ev = pd.read_csv(Path(meta["merged"][variant]["dir"]) / "ev_trips.csv", comment="#")
        ev = ev[(ev.vtype == "emergency") & (ev.arrived == 1)]
        for scale, g in ev.groupby("scale"):
            base = g[g.run == "base"].set_index(["seed", "id"]).duration_s
            pre = g[g.run != "base"].set_index(["seed", "id"]).duration_s
            both = base.index.intersection(pre.index)
            per_km = (g.duration_s / g.route_length_m).median() * 1000
            p = float(stats.wilcoxon(base[both], pre[both]).pvalue) if len(both) > 1 else None
            rows.append({
                "variant": variant, "description": desc, "scale": float(scale),
                "evs": int(len(both)), "seeds": sorted(int(s) for s in g.seed.unique()),
                "base_median_s": float(base.median()), "pre_median_s": float(pre.median()),
                "improvement_pct": float(100 * (1 - pre.median() / base.median())),
                "base_min_per_3km": float(base.median() / g.route_length_m.median() * 3000 / 60),
                "pre_min_per_3km": float(pre.median() / g.route_length_m.median() * 3000 / 60),
                "p_wilcoxon": p, "s_per_km": float(per_km),
            })  # fmt: skip
    return rows


# ---- learning curves -------------------------------------------------------------------------
TRAIN_RUNS = {"dqn": ("dqn", "twin1_dqn_seed{}"), "ippo": ("ppo_ippo", "twin1_ppo_seed{}")}


def learning_curves(runs: Path = RUNS_DIR, fixture: str = "izmir_twin_v1") -> dict:
    """Per-episode return and simulated waiting time of the training runs (episodes.csv).

    A run folder can hold rows of earlier, aborted attempts; only the rows after the last
    restart (each attempt writes its own header line) belong to the evaluated checkpoint."""
    out: dict[str, dict[str, list]] = {}
    for algo, (folder, name) in TRAIN_RUNS.items():
        for seed in (0, 1, 2):
            f = runs / folder / fixture / name.format(seed) / "episodes.csv"
            if not f.exists():
                continue
            lines = f.read_text("utf-8").splitlines()
            head = max(i for i, line in enumerate(lines) if line.startswith("episode,"))
            df = pd.read_csv(io.StringIO("\n".join(lines[head:])))
            out.setdefault(algo, {})[str(seed)] = [
                [int(r.episode), round(float(r.return_mean), 4),
                 round(float(r.sim_mean_waiting_time_s), 2)]
                for r in df.itertuples()
            ]  # fmt: skip
    return out


# ---- figures ---------------------------------------------------------------------------------
def _save(fig, out: Path, stem: str, caption: str, captions: dict[str, str]) -> None:
    import matplotlib.pyplot as plt

    plt.rcParams["svg.hashsalt"] = "corridor"  # stable element ids: no diff on rebuild
    fig.tight_layout()
    fig.savefig(out / f"{stem}.png", dpi=160, metadata={"Software": None})
    fig.savefig(out / f"{stem}.svg", metadata={"Date": None})
    captions[stem] = caption
    import matplotlib.pyplot as plt

    plt.close(fig)


def figures(summary: dict, gw: list[dict], out: Path, seeds: list[int]) -> dict[str, str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    captions: dict[str, str] = {}
    colours = {"fixed_time": "#8a94a6", "webster": "#d29922", "dqn": "#2f6fdb", "ippo": "#3fb950"}
    src = (f"Source: SUMO digital twin izmir_twin_v1 (simulation), held-out seeds "
           f"{seeds[0]}–{seeds[-1]} (n = {len(seeds)}), 1 h after a 300 s warm-up; "
           "DQN/IPPO = mean of 3 training seeds. Error bars: 95 % CI.")  # fmt: skip
    scen = list(summary["scenarios"])
    for metric in ("mean_waiting_time_s", "mean_travel_time_s", "co2_g_per_km", "mean_stops"):
        label, unit = METRICS[metric]
        fig, ax = plt.subplots(figsize=(9, 3.8))
        w = 0.2
        for i, c in enumerate(CONTROLLERS):
            ys = [summary["scenarios"][s].get(c, {}).get(metric, {}) for s in scen]
            ax.bar(np.arange(len(scen)) + (i - 1.5) * w, [y.get("mean", np.nan) for y in ys], w,
                   yerr=[y.get("ci95", 0) for y in ys], capsize=3, label=NAMES[c],
                   color=colours[c])  # fmt: skip
        ax.set_xticks(
            np.arange(len(scen)), [textwrap.fill(scen_name(s), 18) for s in scen], fontsize=8
        )
        ax.set_ylabel(f"{label} ({unit})")
        ax.legend(ncols=4, fontsize=8, frameon=False)
        ax.spines[["top", "right"]].set_visible(False)
        _save(fig, out, f"controllers_{metric}", f"{label} by controller and scenario. {src}",
              captions)  # fmt: skip
    # relative change vs fixed-time, peak scenario
    fig, ax = plt.subplots(figsize=(7, 3.4))
    peak = summary["scenarios"].get(PEAK, {})
    ms = ["mean_travel_time_s", "mean_waiting_time_s", "mean_stops", "co2_g_per_km"]
    for i, c in enumerate(["webster", "dqn", "ippo"]):
        vs = [peak.get(c, {}).get("vs_fixed_time", {}).get(m, {}) for m in ms]
        ax.barh(np.arange(len(ms)) + (i - 1) * 0.25, [v.get("rel_pct", np.nan) for v in vs], 0.25,
                xerr=[v.get("rel_ci_pct", 0) for v in vs], capsize=3, label=NAMES[c],
                color=colours[c])  # fmt: skip
    for m_i, m in enumerate(ms):
        if m in TARGETS:
            _, b, t, _ = TARGETS[m]
            ax.plot([100 * (t / b - 1)] * 2, [m_i - 0.4, m_i + 0.4], "k--", lw=1)
    ax.set_yticks(np.arange(len(ms)), [METRICS[m][0] for m in ms])
    ax.axvline(0, color="#444", lw=0.8)
    ax.set_xlabel("change vs fixed-time (%)  ·  dashed: proposal target")
    ax.legend(fontsize=8, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, out, "peak_vs_fixed_time",
          f"Morning peak: paired change against fixed-time on the same seeds. {src}", captions)  # fmt: skip
    if gw:
        # EV transit with and without the green wave, every variant, ×1.0 and ×1.5
        df = pd.DataFrame(gw)
        fig, ax = plt.subplots(figsize=(8, 3.6))
        labels = [f"{r.variant}\n×{r.scale:g}" for r in df.itertuples()]
        x = np.arange(len(df))
        ax.bar(x - 0.2, df.base_min_per_3km, 0.4, label="without green wave", color="#8a94a6")
        ax.bar(x + 0.2, df.pre_min_per_3km, 0.4, label="with green wave", color="#2f6fdb")
        ax.set_xticks(x, labels, fontsize=7)
        ax.set_ylabel("EV transit, median (min / 3 km)")
        ax.set_ylim(0, None)
        ax.legend(fontsize=8, frameon=False, ncols=2, loc="lower center", bbox_to_anchor=(0.5, 1.0))
        ax.spines[["top", "right"]].set_visible(False)
        gseeds = df.seeds.iloc[0]
        _save(fig, out, "ev_transit_with_without",
              "Emergency vehicle transit over the corridor route, scaled to 3 km, median of 10 "
              f"EVs per run on held-out seeds {gseeds[0]}–{gseeds[-1]}, with and without the "
              "green wave, Webster base control. Source: SUMO digital twin izmir_twin_v1 "
              "(simulation), corridor_ai.reporting.greenwave_v1_0.", captions)  # fmt: skip
        fig, ax = plt.subplots(figsize=(7, 3.4))
        variants = list(dict.fromkeys(df.variant))
        for i, sc in enumerate(sorted(df.scale.unique())):
            d = df[df.scale == sc].set_index("variant").reindex(variants)
            ax.bar(np.arange(len(variants)) + (i - 0.5) * 0.35, d.improvement_pct, 0.35,
                   label=f"demand ×{sc:g}", color=["#2f6fdb", "#d1242f"][i % 2])  # fmt: skip
        ax.axhline(50, color="k", ls="--", lw=1)
        ax.text(len(variants) - 0.5, 51, "target ≥ 50 %", ha="right", fontsize=8)
        ax.set_xticks(np.arange(len(variants)), variants, fontsize=8, rotation=15)
        ax.set_ylabel("EV transit saved (median, %)")
        ax.legend(fontsize=8, frameon=False)
        ax.spines[["top", "right"]].set_visible(False)
        gseeds = df.seeds.iloc[0]
        _save(fig, out, "greenwave_variants",
              "Emergency green corridor: median EV transit saved by each variant kept on training "
              f"seeds, on held-out seeds {gseeds[0]}–{gseeds[-1]}, 10 EVs per run, Webster "
              "base control. Source: SUMO digital twin izmir_twin_v1 (simulation).", captions)  # fmt: skip
    return captions


def learning_figure(curves: dict, out: Path, captions: dict[str, str]) -> None:
    if not curves:
        return
    import matplotlib.pyplot as plt

    colours = {"dqn": "#2f6fdb", "ippo": "#3fb950"}
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    for algo, seeds in curves.items():
        for i, (_, rows) in enumerate(sorted(seeds.items())):
            a = np.array(rows)
            k = max(1, len(a) // 30)  # moving mean over ~1/30 of the run
            for ax, col in zip(axes, (1, 2), strict=True):
                ax.plot(a[k - 1 :, 0], np.convolve(a[:, col], np.ones(k) / k, mode="valid"),
                        color=colours[algo], alpha=0.85, lw=1.2,
                        label=f"{NAMES[algo]}" if i == 0 else None)  # fmt: skip
    axes[0].set_ylabel("episode return (mean per agent)")
    axes[1].set_ylabel("simulated waiting time (s / vehicle)")
    for ax in axes:
        ax.set_xlabel("training episode")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(fontsize=8, frameon=False)
    seeds = sorted({s for v in curves.values() for s in v})
    _save(fig, out, "learning_curves",
          "Training on the digital twin: return and waiting time per episode (moving mean), one "
          f"line per training seed ({', '.join(seeds)}); DQN episodes simulate 30 min, IPPO "
          "episodes 1 h, so the two returns are not on one scale; episodes use randomised "
          "demand, so they are not the held-out evaluation. Source: ai/runs/*/izmir_twin_v1/*/episodes.csv "
          "(SUMO izmir_twin_v1, simulation).", captions)  # fmt: skip


def violations(summary: dict, scen: str, ctrl: str) -> float:
    """Safety violations summed over every run of a controller in a scenario. DQN/IPPO rows are
    means over their policies (summary config "groups"), so their members are counted instead."""
    rows = summary["scenarios"][scen]
    members = summary["config"].get("groups", {}).get(ctrl, [ctrl])
    got = [rows[m] for m in members if m in rows and "safety_violations" in rows[m]]
    if not got:
        return float("nan")
    return float(sum(r["safety_violations"]["mean"] * r["n"] for r in got))


def safety_figure(summary: dict, out: Path, seeds: list[int], captions: dict[str, str]) -> None:
    import matplotlib.pyplot as plt

    scen = list(summary["scenarios"])
    viol = np.array([[violations(summary, s, c) for c in CONTROLLERS] for s in scen])
    fig, ax = plt.subplots(figsize=(7.5, 2.8))
    from matplotlib.colors import ListedColormap

    ax.imshow(np.where(np.isnan(viol), 0, viol > 0), cmap=ListedColormap(["#d9f2de", "#f8d0cf"]),
              vmin=0, vmax=1, aspect="auto")  # fmt: skip
    for i in range(len(scen)):
        for j in range(len(CONTROLLERS)):
            v = viol[i, j]
            ax.text(j, i, "–" if np.isnan(v) else f"{v:.0f}", ha="center", va="center", fontsize=10)
    ax.set_xticks(range(len(CONTROLLERS)), [NAMES[c] for c in CONTROLLERS])
    ax.set_yticks(range(len(scen)), [scen_name(s) for s in scen], fontsize=8)
    ax.set_title("Signal safety violations (count over all runs)", fontsize=10)
    _save(fig, out, "safety_summary",
          "Safety rule violations counted by the phase machine (min green 10 s, max green 60 s, "
          "yellow 3 s, all-red 1 s, no conflicting greens) over every evaluation run, held-out "
          f"seeds {seeds[0]}–{seeds[-1]}; DQN/IPPO cells cover all three training seeds. "
          "Source: SUMO digital twin izmir_twin_v1 (simulation).", captions)  # fmt: skip


# ---- scorecard -------------------------------------------------------------------------------
def scorecard(summary: dict, gw: list[dict], ceil: dict | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for metric, (kpi, base, target, unit) in TARGETS.items():
        scen = PEAK
        tgt_pct = 100 * (target / base - 1)
        parts, status = [], None
        for c in (PRIMARY, SECOND):
            v = summary["scenarios"][scen].get(c, {}).get("vs_fixed_time", {}).get(metric)
            if not v:
                continue
            st = _status(v["rel_pct"], tgt_pct, v.get("p_wilcoxon"))
            status = status or st  # the primary AI decides the status
            parts.append(f"{NAMES[c]} {v['rel_pct']:+.1f} % ± {v['rel_ci_pct']:.1f} "
                         f"(p {_fmt_p(v.get('p_wilcoxon'))})")  # fmt: skip
        rows.append({
            "kpi": kpi,
            "target": f"{base:g} → {target:g} {unit} ({tgt_pct:+.1f} %) vs fixed-time",
            "result": "; ".join(parts) + f" vs fixed-time, {SCEN_NAMES[scen]}",
            "status": status or "pending",
            "note": "Relative change on the twin; the twin's absolute values differ from the proposal's field baseline.",
        })  # fmt: skip
    kpi, base, target, unit = EV_TARGET
    tgt_pct = 100 * (target / base - 1)
    if gw:
        df = pd.DataFrame(gw)
        best = df.loc[df[df.scale == 1.0].improvement_pct.idxmax()]
        st = _status(-best.improvement_pct, tgt_pct, best.p_wilcoxon)
        rows.append({
            "kpi": kpi,
            "target": f"{base:g} → {target:g} {unit} ({tgt_pct:+.1f} %); at least −50 %",
            "result": (f"best variant '{best.variant}': −{best.improvement_pct:.1f} % median "
                       f"({best.base_min_per_3km:.1f} → {best.pre_min_per_3km:.1f} min per 3 km, "
                       f"p {_fmt_p(best.p_wilcoxon)})"
                       + (f"; empty-corridor ceiling {ceil['max_saving_pct']['1']:.1f} %"
                          if ceil else "")),
            "status": st,
            "note": "Held-out seeds, demand ×1.0, Webster base control; EVs obey red lights and other drivers do not yield (ASSUMPTION).",
        })  # fmt: skip
    else:
        rows.append({"kpi": kpi, "target": f"{base:g} → {target:g} {unit}", "result": "not run",
                     "status": "pending"})  # fmt: skip
    if BENCH.exists():
        b = json.loads(BENCH.read_text())
        p95 = _bench_p95(b)
        rows.append({
            "kpi": "Edge inference latency",
            "target": "under 85 ms per frame",
            "result": f"p95 {p95:.1f} ms per frame on the development laptop (Apple M-series, fine-tuned YOLOv8n)" if p95 else "see edge/reports/detection",
            "status": "partial",
            "note": "Met on the laptop; the Jetson/TensorRT target hardware was not reachable (edge/reports/detection/REPORT.md).",
        })  # fmt: skip
    rows.append({"kpi": "Fail-safe response", "target": "under 35 ms", "result": "",
                 "status": "pending", "owner": "Tolga (hardware/)",
                 "note": "Needs the ESP32 board and interlock; the simulator shows the logic only."})  # fmt: skip
    viol = int(round(np.nansum([violations(summary, s, c) for s in summary["scenarios"]
                                for c in CONTROLLERS])))  # fmt: skip
    rows.append({"kpi": "Signal safety violations", "target": "0 (min green 10 s, max 60 s, yellow 3 s, all-red 1 s, no conflicts)",
                 "result": f"{viol} in all evaluation runs", "status": "met" if viol == 0 else "not_met"})  # fmt: skip
    rows.append({"kpi": "Queueing, Webster from field values, CAPEX/OPEX", "target": "analysis report",
                 "result": "", "status": "pending", "owner": "Ayça (analysis/)"})  # fmt: skip
    return rows


def _bench_p95(b: dict) -> float | None:
    """Fastest p95 frame total (ms) over the runtimes of edge/reports/detection/benchmark.json."""
    vals = [r["total_ms"]["p95"] for r in b.get("runtimes", {}).values() if "total_ms" in r]
    return min(vals) if vals else None


# ---- report ----------------------------------------------------------------------------------
def build(eval_dir: Path, gw_dir: Path, out: Path) -> dict:
    summary = json.loads((eval_dir / "summary.json").read_text())
    seeds = summary["config"]["eval_seeds"]
    gw = greenwave(gw_dir) if (gw_dir / "heldout.json").exists() else []
    out.mkdir(parents=True, exist_ok=True)
    captions = figures(summary, gw, out / "figures", seeds)
    curves = learning_curves()
    learning_figure(curves, out / "figures", captions)
    safety_figure(summary, out / "figures", seeds, captions)
    ceil = ceiling(gw_dir, gw)
    card = scorecard(summary, gw, ceil)
    cams = camera_sessions(list(summary["scenarios"]))
    tables = out / "tables"
    tables.mkdir(exist_ok=True)
    flat = []
    for s, ctrls in summary["scenarios"].items():
        for c, r in ctrls.items():
            row = {"scenario": s, "controller": c, "n": r["n"]}
            for m in (*METRICS, "trips", "arrived", "unfinished", "teleports", "safety_violations"):
                if m in r:
                    row[m] = round(r[m]["mean"], 3)
                    row[f"{m}_ci95"] = round(r[m]["ci95"], 3)
            for ref in ("fixed_time", "webster"):
                for m, v in r.get(f"vs_{ref}", {}).items():
                    row[f"{m}_vs_{ref}_pct"] = round(v["rel_pct"], 2)
                    row[f"{m}_vs_{ref}_p"] = v.get("p_wilcoxon")
            flat.append(row)
    pd.DataFrame(flat).to_csv(tables / "controllers.csv", index=False)
    if gw:
        pd.DataFrame(gw).drop(columns=["seeds"]).to_csv(tables / "greenwave.csv", index=False)
    results = {
        "meta": {
            "title": "Results v1.0 on the digital twin izmir_twin_v1",
            "source": "SUMO digital twin izmir_twin_v1 (simulation), corridor_ai.reporting.eval_v1_0 / greenwave_v1_0",
            "seeds": seeds, "horizon_s": summary["config"]["horizon_s"],
            "note": "Simulation only. Relative results on an OSM twin with IZUM-calibrated demand at a network-capacity factor and estimated (Webster) signal plans, not field plans.",
            # time of the newest input, not of the build: a rebuild changes nothing
            "built_at": datetime.fromtimestamp(max(p.stat().st_mtime for p in (
                eval_dir / "summary.json", gw_dir / "heldout.json") if p.exists()), UTC
            ).isoformat(timespec="seconds"),
            "webster_saturation_flow": summary["config"].get("webster_saturation_flow"),
        },
        "scorecard": card,
        "controllers": CONTROLLERS,
        "scenarios": {s: {c: {m: v for m, v in r.items() if isinstance(v, dict) and "mean" in v}
                          for c, r in ctrls.items() if c in CONTROLLERS}
                      for s, ctrls in summary["scenarios"].items()},
        "greenwave_ceiling": ceil,
        "camera_sessions": cams,
        "greenwave": [{k: g[k] for k in ("variant", "description", "scale", "improvement_pct",
                                         "base_min_per_3km", "pre_min_per_3km", "p_wilcoxon")}
                      for g in gw],
        "learning_curves": curves,
        "figures": captions,
    }  # fmt: skip
    (out / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), "utf-8")
    (out / "REPORT.md").write_text(report_md(summary, gw, card, captions, ceil, cams), "utf-8")
    print(f"written {out}")
    return results


def scen_name(s: str) -> str:
    if s in SCEN_NAMES:
        return SCEN_NAMES[s]
    if s.startswith("camera_calibrated_"):  # camera_calibrated_<YYYYMMDD>_<label>
        _, _, date, *label = s.split("_")
        return f"Camera session {date[:4]}-{date[4:6]}-{date[6:]} {' '.join(label)}".strip()
    return s


def executive_summary(
    summary: dict, gw: list[dict], card: list[dict], ceil: dict | None = None
) -> list[str]:
    """Plain-language summary for non-experts, computed from the same numbers as the tables."""
    count = {
        k: sum(r["status"] == k for r in card) for k in ("met", "partial", "not_met", "pending")
    }
    runs = sum(r["n"] for s in summary["scenarios"].values() for c, r in s.items()
               if c not in summary["config"].get("groups", {}))  # fmt: skip
    peak = summary["scenarios"][PEAK][PRIMARY]["vs_fixed_time"]
    wait, travel = peak["mean_waiting_time_s"], peak["mean_travel_time_s"]
    better, unclear = [], []
    for s, ctrls in summary["scenarios"].items():
        v = ctrls.get(PRIMARY, {}).get("vs_fixed_time", {}).get("mean_waiting_time_s")
        if not v:
            continue
        p = v.get("p_wilcoxon")
        (better if v["rel_pct"] < 0 and p is not None and p < 0.05 else unclear).append(
            f"{scen_name(s)} ({v['rel_pct']:+.1f} %)"
        )
    best_gw = max(gw, key=lambda g: g["improvement_pct"]) if gw else None
    L = ["## In short (for non-experts)", "",
         "- **What was tested:** four ways of running the 24 traffic lights of the Alsancak–Konak "
         "model: today's fixed timing, the classic Webster method, and two learned (AI) "
         f"controllers, DQN and IPPO, in {runs} one-hour simulation runs on traffic the AI had "
         "never seen during training. Computer simulation only.",
         f"- **Morning peak:** the main AI controller (DQN) cut the average waiting at lights by "
         f"{-wait['rel_pct']:.1f} % and the travel time by {-travel['rel_pct']:.1f} % compared "
         f"with fixed timing. The proposal aimed for {100 * (1 - TARGETS['mean_waiting_time_s'][2] / TARGETS['mean_waiting_time_s'][1]):.1f} % "
         f"and {100 * (1 - TARGETS['mean_travel_time_s'][2] / TARGETS['mean_travel_time_s'][1]):.1f} %: the direction is right and "
         "the effect is statistically clear, but it is much smaller than planned.",
         "- **Where the AI helps:** waiting clearly lower in " + (", ".join(better) or "no scenario")
         + "; no clear difference in " + (", ".join(unclear) or "no scenario") + ".",
    ]  # fmt: skip
    if best_gw:
        normal = [g for g in gw if g["scale"] == 1.0]
        best_1 = max(normal, key=lambda g: g["improvement_pct"]) if normal else best_gw
        L.append(
            f"- **Ambulance green wave:** {best_1['improvement_pct']:.1f} % shorter trips through "
            f"the corridor at normal demand, up to {best_gw['improvement_pct']:.1f} % at "
            f"demand ×{best_gw['scale']:g} (median over 10 held-out seeds); the target of 50 % "
            "was not reached."
            + (
                f" Even with every light green on an empty road the ambulance cannot be more than "
                f"{ceil['max_saving_pct']['1']:.0f} % faster at normal demand, so 50 % is out of "
                "reach on this route."
                if ceil
                else ""
            )
        )
    safe = all(r["status"] == "met" for r in card if r["kpi"].startswith("Signal safety"))
    if safe:
        safety = (
            "- **Safety:** 0 rule violations (minimum/maximum green, yellow, all-red, "
            f"conflicting greens) in all {runs} runs."
        )
    else:
        safety = "- **Safety:** violations were found; see the safety figure."
    L += [
        safety,
        f"- **Scorecard:** {count['met']} met, {count['partial']} partly met, "
        f"{count['not_met']} not met, {count['pending']} pending (owned by other team "
        "members). Partly met means: right direction and statistically clear, target missed.",
        "- **Caveat:** the model carries only part of the real counted traffic without "
        "gridlock and uses estimated signal plans, so these are relative results on the "
        "model, not predictions for Izmir.",
        "",
    ]
    return L


CHANGES_SINCE_V03 = [
    "## Changes since v0.3",
    "",
    "- **Network:** v0.3 ran on `osm_corridor_v1` (AI-side placeholder). v1.0 runs on the "
    "digital twin `izmir_twin_v1` built in `simulation/`: OSM network, IZUM-calibrated demand, "
    "ESHOT buses, an incident scenario, routes sorted by departure (an unsorted file had lost "
    "about 60 % of the demand). Absolute numbers are therefore not comparable with v0.3.",
    "- **Policies:** DQN and IPPO retrained from scratch on the twin with the v0.3 settings "
    "(3 seeds each); every AI row is the mean over the three seeds.",
    "- **Webster:** saturation flow swept (1500–1900 veh/h/lane) on training seeds per scenario "
    "instead of the fixed ASSUMPTION of 1800.",
    "- **KPIs in proposal units:** minutes per 3 km, g/km CO₂, l/100 km fuel, stops, "
    "completed and unfinished trips, and a scorecard against the proposal targets.",
    "- **Green wave:** v0.3's best was 38 % against fixed-time on `osm_corridor_v1` with all "
    "11 lights. v1.0 measures against Webster on the twin, selects variants on training seeds "
    "and reports them on held-out seeds; the base, the network and the selection differ, so "
    "the two numbers are not a trend.",
    "- **Not rerun:** the 15-min forecast (TASK-303) is still evaluated on the toy corridor "
    "only (gap G17).",
    "",
]


def report_md(
    summary: dict,
    gw: list[dict],
    card: list[dict],
    captions: dict,
    ceil: dict | None = None,
    cams: list[dict] | None = None,
) -> str:
    seeds = summary["config"]["eval_seeds"]
    cfg = summary["config"]
    L = [
        "# Results v1.0: digital twin izmir_twin_v1",
        "",
        "> **Simulation only.** SUMO digital twin of the Alsancak–Konak corridor (OSM network, "
        "IZUM-calibrated demand at a network-capacity factor, estimated Webster signal plans, "
        "not field plans). Numbers are relative results on this model, not measurements in Izmir.",
        "",
        f"Built by `python -m corridor_ai.reporting.results_v1_0` from `ai/runs/eval/v1_0/` and "
        f"`ai/runs/emergency/izmir_twin_v1/gw_v1_0/`. Held-out seeds {seeds[0]}–{seeds[-1]} "
        f"(n = {len(seeds)}), {cfg['horizon_s'] // 60} min after a {cfg['warmup_s']} s warm-up. "
        "DQN and IPPO rows are the mean of three training seeds (0, 1, 2) per held-out seed. "
        "Webster uses the saturation flow that was best on training seeds 0–4 per scenario: "
        + ", ".join(
            f"{k} {v:g} veh/h/lane" for k, v in (cfg.get("webster_saturation_flow") or {}).items()
        )
        + ". 95 % CIs from the t-distribution; paired tests on the same seeds.",
        "",
        *executive_summary(summary, gw, card, ceil),
        "## Scorecard against the proposal",
        "",
        "Rule, fixed before reading the numbers: **met** = the target change is reached; "
        "**partial** = right direction and paired Wilcoxon p < 0.05; **not met** otherwise; "
        "**pending** = not measurable here (owner named). Primary AI: DQN (the demo's default).",
        "",
        "| KPI | Target | Result | Status |",
        "|---|---|---|---|",
    ]
    for r in card:
        res = f"*in progress: {r['owner']}*" if r.get("owner") else r["result"]
        L.append(f"| {r['kpi']} | {r['target']} | {res} | **{r['status'].replace('_', ' ')}** |")
    L += ["", "## Controllers by scenario", ""]
    for s, ctrls in summary["scenarios"].items():
        L += [f"### {scen_name(s)}", "",
              "| Controller | Travel time (s) | min per 3 km | Waiting (s) | Stops | CO₂ (g/km) | Fuel (l/100 km) | Arrived / unfinished | Waiting vs fixed-time | Waiting vs Webster |",
              "|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
        for c in CONTROLLERS:
            r = ctrls.get(c)
            if not r:
                continue

            def f(m, d=1, r=r):
                return f"{r[m]['mean']:.{d}f} ± {r[m]['ci95']:.{d}f}" if m in r else "—"

            def vs(ref, r=r):
                v = r.get(f"vs_{ref}", {}).get("mean_waiting_time_s")
                return f"{v['rel_pct']:+.1f} % (p {_fmt_p(v.get('p_wilcoxon'))})" if v else "—"

            L.append(f"| {NAMES[c]} | {f('mean_travel_time_s')} | {f('min_per_3km', 2)} | "
                     f"{f('mean_waiting_time_s')} | {f('mean_stops', 2)} | {f('co2_g_per_km')} | "
                     f"{f('fuel_l_per_100km', 2)} | {r['arrived']['mean']:.0f} / "
                     f"{r['unfinished']['mean']:.0f} | {vs('fixed_time')} | {vs('webster')} |")  # fmt: skip
        L.append("")
    if gw:
        L += ["## Emergency green corridor (held-out seeds)", "",
              "Variants were chosen on training seeds 2000–2009 (`gw_v1_0/kept.json`: a variant is "
              "kept when it adds at least 0.5 points of median improvement and still recovers at "
              "least 90 % of the releases within 180 s), then run once on held-out seeds 1000–1009 "
              "at demand ×1.0 and ×1.5. 10 EVs per run; EVs obey red lights; other drivers do not "
              "yield (ASSUMPTION).", "",
              "| Variant | Demand | EVs | Transit without → with (median, s) | min per 3 km | Saved | Wilcoxon p |",
              "|---|---|---|---|---|---|---|"]  # fmt: skip
        for g in gw:
            L.append(f"| {g['variant']}: {g['description']} | ×{g['scale']:g} | {g['evs']} | "
                     f"{g['base_median_s']:.0f} → {g['pre_median_s']:.0f} | "
                     f"{g['base_min_per_3km']:.1f} → {g['pre_min_per_3km']:.1f} | "
                     f"**{g['improvement_pct']:.1f} %** | {_fmt_p(g['p_wilcoxon'])} |")  # fmt: skip
        best = max(g["improvement_pct"] for g in gw)
        L += ["", f"The ≥ 50 % target is {'reached' if best >= 50 else '**not reached**'}: the best "
              f"held-out result is {best:.1f} %.", ""]  # fmt: skip
        if ceil:
            m = ceil["max_saving_pct"]
            L += [f"**Ceiling (empty corridor).** The combined variant on a near-empty network "
                  f"(demand ×{ceil['scale']:g}, same held-out seeds, {ceil['evs']} EVs) needs "
                  f"{ceil['empty_with_median_s']:.0f} s (median; {ceil['empty_without_median_s']:.0f} s "
                  "without the green wave). No signal strategy can beat that, so against the "
                  "no-preemption transit the most this route allows is "
                  + ", ".join(f"{v:.1f} % at ×{k}" for k, v in m.items())
                  + ". At normal demand the 50 % target is therefore out of reach on this route "
                  "with these speed limits, whatever the lights do.", ""]  # fmt: skip
    for c in cams or []:
        L += [f"## Camera session {c['start_local'][:16].replace('T', ' ')} (live data → twin demand)",
              "",
              f"Tekel Meydanı camera, session `{c['session']}`, {c['bins']} bins of 5 min "
              f"(filled from the session mean: {c['filled_bins'] or 'none'}). The counts set the "
              f"demand on the two twin edges the camera sees ({c['share_of_entering_demand'] * 100:.0f} % "
              "of the entering demand); the rest is the IZUM profile (ADR 0008). They never choose "
              f"a signal (ADR 0006). GEH < 5 in **{c['geh_share_below_5'] * 100:.0f} %** of the "
              f"edge-bins over seeds {', '.join(map(str, c['seeds']))}.", "",
              "| Twin edge | Counted (veh/h, mean) | Twin (veh/h, mean) | Bins with GEH < 5 |",
              "|---|---|---|---|"]  # fmt: skip
        for e, v in c["edges"].items():
            L.append(f"| {e} | {v['measured_mean_vph']:.0f} | {v['model_mean_vph']:.0f} | "
                     f"{v['geh_below_5']} / {v['bins']} |")  # fmt: skip
        L += ["", "The camera can only add simulated vehicles. Where the IZUM profile already "
              "puts more on an edge than the camera counted, the twin stays above the count; the "
              "counter itself is not checked against a hand count yet.", ""]  # fmt: skip
    L += ["## Figures", ""]
    for stem, cap in captions.items():
        L += [f"![{stem}](figures/{stem}.png)", "", f"*{cap}*", ""]
    L += [*CHANGES_SINCE_V03, "## Limits", "",
          "- The twin's demand is the IZUM counts scaled to what the network carries without "
          "gridlock (simulation/validation/REPORT.md): GEH < 5 is not reached against the full "
          "counts, so absolute travel times are not Izmir's.",
          "- Signal plans are estimated with Webster, not the municipality's field plans.",
          "- Policies were trained on the same twin (training seeds) and tested on unseen seeds; "
          "they were not tested on another network.",
          "- Camera-calibrated scenarios cover only the two twin edges the Tekel camera sees; "
          "the rest of the demand is the IZUM profile (ADR 0008).",
          "- Edge latency was measured on the development laptop; the Jetson/TensorRT target "
          "was not reachable.", ""]  # fmt: skip
    return "\n".join(L)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--eval-dir", type=Path, default=EVAL_DIR)
    ap.add_argument("--gw-dir", type=Path, default=GW_DIR)
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    args = ap.parse_args(argv)
    build(args.eval_dir, args.gw_dir, args.out)


if __name__ == "__main__":
    main()
