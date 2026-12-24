"""Capacity scan (entry-load factor per hour) and the validation report."""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any

from corridor_twin import demand as D
from corridor_twin import validate as V
from corridor_twin.config import TwinConfig
from corridor_twin.paths import SCEN_DIR, SIM_DIR, VALIDATION_DIR

MAX_TELEPORT_SHARE = 0.01  # of inserted vehicles
MAX_BACKLOG_SHARE = 0.02  # of loaded vehicles


def gridlock_free(stats: dict[str, float]) -> bool:
    return stats["teleports"] <= MAX_TELEPORT_SHARE * max(stats["inserted"], 1) and stats[
        "backlog"
    ] <= MAX_BACKLOG_SHARE * max(stats["loaded"], 1)


def _cfg_file(cfg: TwinConfig, routes: Path, out: Path, end_s: int) -> Path:
    from corridor_twin.scenarios import SUMOCFG

    text = SUMOCFG.format(
        label="scan", routes=str(routes), end=end_s, twin=cfg.name, teleport=300
    ).replace(f"../../../network/{cfg.name}/twin.net.xml.gz", str(cfg.net_out))
    out.write_text(text, "utf-8")
    return out


def scan(
    cfg: TwinConfig, hours: list[str], factors: list[float], seed: int = 1000, knob: str = "entry"
) -> dict:
    """knob "entry": factor on the assumed entry load, observed points at the configured
    observed_scale; knob "observed": factor on the observed points, entries at the configured
    entry_scale."""
    import sumolib

    net = sumolib.net.readNet(str(cfg.net_out), withPrograms=True)
    cand = cfg.work_dir / "candidates.rou.xml"
    if not cand.exists():
        raise FileNotFoundError("run `python -m corridor_twin build` first")
    targets = D.izum_targets(cfg)
    sc = cfg.raw["scenarios"]
    end_s = int(sc["warmup_s"]) + int(sc["hour_s"])
    out: dict[str, Any] = {"criterion": {"max_teleport_share": MAX_TELEPORT_SHARE,
                                         "max_backlog_share": MAX_BACKLOG_SHARE, "seed": seed},
                           "hours": {}}  # fmt: skip
    for h in hours:
        rows = []
        for f in sorted(factors, reverse=True):
            routes = cfg.work_dir / f"scan_{h}_{f:g}.rou.xml"
            if knob == "entry":
                os_ = float(cfg.raw["demand"].get("observed_scale", {}).get(h, 1.0))
                D.build_hour(cfg, net, cfg.net_out, cand, targets, h, routes, entry_scale=f,
                             obs_scale=os_)  # fmt: skip
            else:
                es = float(cfg.raw["demand"]["entry_scale"][h])
                D.build_hour(cfg, net, cfg.net_out, cand, targets, h, routes, entry_scale=es,
                             obs_scale=f)  # fmt: skip
            run = V.run(_cfg_file(cfg, routes, cfg.work_dir / "scan.sumocfg", end_s), seed,
                        cfg.work_dir / "scan_out")  # fmt: skip
            st = run["stats"]
            rows.append({"factor": f, **{k: st[k] for k in ("loaded", "inserted", "backlog",
                         "teleports", "mean_speed_ms", "mean_timeloss_s")},
                         "ok": gridlock_free(st)})  # fmt: skip
            print(f"{h} factor={f:g} {rows[-1]}", flush=True)
        ok = [r["factor"] for r in rows if r["ok"]]
        out["hours"][h] = {"runs": rows, "chosen": max(ok) if ok else None}
    out["knob"] = knob
    name = "capacity_scan.json" if knob == "entry" else "observed_scan.json"
    D.write_json(cfg.generated_dir / name, out)
    return out


# ------------------------------------------------------------------ validation
def _scenario_cfg(name: str) -> Path:
    return SCEN_DIR / name / f"{name}.sumocfg"


def validate(cfg: TwinConfig, seeds: list[int], tag: str = "") -> dict[str, Any]:
    """Run every scenario on `seeds`, compare with the FULL counts and the travel times.
    `tag` names the output (results<tag>.json), e.g. "_full_observed_demand" for a build
    with observed_scale 1.0."""
    import sumolib
    import yaml

    net = sumolib.net.readNet(str(cfg.net_out), withPrograms=True)
    targets = json.loads((cfg.generated_dir / "izum_targets.json").read_text("utf-8"))
    speeds = V.observed_speeds(cfg.data_file("data/raw/izbb-hiz-sure-verileri.xlsx"))
    seg_edges = {k: V.segment_edges(net, spec) for k, spec in V.speed_segments(cfg.raw).items()}
    results: dict[str, Any] = {"seeds": seeds, "scenarios": {}}
    for name in cfg.scenarios:
        meta = yaml.safe_load((SCEN_DIR / name / "scenario.yaml").read_text("utf-8"))
        hour, warm = meta["hour"], meta["warmup_s"]
        obs = {p["edge"]: p["vph"][hour] for p in targets["points"].values()}
        observed = any(p["observed"][hour] for p in targets["points"].values())
        runs = []
        for s in seeds:
            r = V.run(_scenario_cfg(name), s, SIM_DIR / ".cache" / "validate" / name)
            gt = V.geh_table(r["edgedata"], obs, warm)
            seg = {f"{a} -> {b}": round(V.segment_speed_kmh(r["edgedata"], net, e, warm), 1)
                   for (a, b), e in seg_edges.items() if e}  # fmt: skip
            runs.append({"seed": s, "stats": r["stats"], "geh": gt, "segment_kmh": seg})
        gehs = [g["geh"] for run in runs for g in run["geh"]]
        results["scenarios"][name] = {
            "hour": hour,
            "clock": meta["clock"],
            "counts_observed": observed,
            "geh_share_below_5": round(V.geh_share(gehs), 3),
            "geh_n": len(gehs),
            "geh_max": max(gehs) if gehs else None,
            "runs": runs,
            "stats_mean": {k: round(statistics.mean(r["stats"][k] for r in runs), 2)
                           for k in runs[0]["stats"]},  # fmt: skip
        }
    # travel times: snapshot -> scenario
    tt = []
    for (a, b), _ in seg_edges.items():
        for snap, scen in V.SNAPSHOT_SCENARIO.items():
            o = speeds.get((a, b, snap))
            if not o or scen not in results["scenarios"]:
                continue
            sims = [r["segment_kmh"].get(f"{a} -> {b}") for r in results["scenarios"][scen]["runs"]]
            sims = [x for x in sims if x is not None and not math.isnan(x)]
            if sims:
                m = statistics.mean(sims)
                tt.append({"segment": f"{a} -> {b}", "snapshot": snap, "scenario": scen,
                           "observed_kmh": o["speed_kmh"], "n_days": o["n"],
                           "model_kmh": round(m, 1),
                           "ape_pct": round(V.mape([(m, o["speed_kmh"])]), 1)})  # fmt: skip
    results["travel_times"] = tt
    results["segment_edges"] = {f"{a} -> {b}": e for (a, b), e in seg_edges.items()}
    VALIDATION_DIR.mkdir(exist_ok=True)
    slim = json.loads(json.dumps(results, default=str))
    D.write_json(VALIDATION_DIR / f"results{tag}.json", slim)
    write_figures(results, targets, tag)
    scan_figure(cfg)
    return results


def scan_figure(cfg: TwinConfig) -> None:
    """Backlog share per factor and hour, from both scans (the gridlock criterion)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    files = [("capacity_scan.json", "entry load factor (observed share as configured)"),
             ("observed_scan.json", "observed-count share (entries as configured)")]  # fmt: skip
    have = [(cfg.generated_dir / f, t) for f, t in files if (cfg.generated_dir / f).exists()]
    if not have:
        return
    fig, axes = plt.subplots(1, len(have), figsize=(5.0 * len(have), 3.8), squeeze=False)
    for ax, (path, title) in zip(axes[0], have, strict=True):
        data = json.loads(path.read_text("utf-8"))
        for h, r in data["hours"].items():
            runs = sorted(r["runs"], key=lambda x: x["factor"])
            ax.plot([x["factor"] for x in runs],
                    [100 * x["backlog"] / max(x["loaded"], 1) for x in runs],
                    marker="o", label=f"{h} (largest OK: {r['chosen']})")  # fmt: skip
        ax.axhline(100 * MAX_BACKLOG_SHARE, color="#888", ls="--", lw=1, label="limit 2 %")
        ax.set_xlabel(title)
        ax.set_ylabel("vehicles never inserted (% of loaded)")
        ax.set_ylim(bottom=0)
        ax.legend(fontsize=7)
    fig.text(0.01, 0.01, f"Source: SUMO runs of izmir_twin_v1, seed {data['criterion']['seed']}"
             " (generated/*_scan.json)", fontsize=6, color="#555")  # fmt: skip
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(VALIDATION_DIR / "figures" / "capacity_scan.png", dpi=130)
    plt.close(fig)


def write_figures(results: dict[str, Any], targets: dict[str, Any], tag: str = "") -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir = VALIDATION_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(5.2, 4.6))
    hi = 0.0
    markers = {"am_peak": "o", "pm_peak": "s", "base": "^"}
    for name, mk in markers.items():
        r = results["scenarios"].get(name)
        if not r:
            continue
        xs = [g["count_vph"] for run in r["runs"] for g in run["geh"]]
        ys = [g["model_vph"] for run in r["runs"] for g in run["geh"]]
        lab = f"{name} ({'observed' if r['counts_observed'] else 'profile-scaled'})"
        ax.scatter(xs, ys, marker=mk, label=lab, alpha=0.7)
        hi = max([hi, *xs, *ys])
    xs = list(range(0, int(hi * 1.1) + 1, max(int(hi / 50), 1)))
    ax.plot(xs, xs, color="#888", lw=1)
    for k in (5,):  # GEH = 5 band
        up = [x + (k * k + math.sqrt(k**4 + 8 * k * k * x)) / 2 for x in xs]
        lo = [max(x - (math.sqrt(k**4 + 8 * k * k * x) - k * k) / 2, 0) for x in xs]
        ax.fill_between(xs, lo, up, color="#ccc", alpha=0.4, label="GEH < 5")
    ax.set_xlabel("Count target (veh/h)")
    ax.set_ylabel("Simulated (veh/h, per 15-min interval)")
    seeds = ", ".join(map(str, results["seeds"]))
    what = "full observed demand" if tag else "runnable scenarios"
    ax.set_title(f"izmir_twin_v1, {what}\nseeds {seeds}", fontsize=9)
    ax.legend(fontsize=7)
    fig.text(0.01, 0.01, "Source: IZUM counts (IZBB open data), SUMO runs of the twin",
             fontsize=6, color="#555")  # fmt: skip
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(fig_dir / f"geh_scatter{tag}.png", dpi=130)
    plt.close(fig)
