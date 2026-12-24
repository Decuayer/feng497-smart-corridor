"""Validation of izmir_twin_v2 at 100 % demand, on seeds the calibration never saw.

    python -m corridor_twin --twin izmir_twin_v2 validate --seeds 3000 3001 3002 3003 3004

Every scenario is compared with the full counts and the observed speeds; deadlocks (rings of
full edges without any outflow) are separated from heavy but moving congestion; the network MFD
gives the critical accumulation. Writes validation/results_v2.json, figures/v2_*.png and the
tables of REPORT_v2.md. A target is "met" only if the mean over the seeds meets it.
"""

from __future__ import annotations

import json
import math
import statistics
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import yaml

from corridor_twin import demand as D
from corridor_twin import queues as Q
from corridor_twin import validate as V
from corridor_twin.config import TwinConfig
from corridor_twin.paths import VALIDATION_DIR

PERIOD_S = 300
MFD_FACTORS = (0.4, 0.6, 0.8, 1.0, 1.2)
MFD_BIN_VEH = 100
# snapshot of the IZBB speed file -> scenario of the same hour
SNAPSHOTS = {"08:15": "am_peak_100", "09:15": "am_peak_100", "19:05": "offpeak"}
TOMTOM_KMH = {"am_peak_100": 23.4, "pm_peak_100": 17.3}
TOMTOM_RANGE = (17.3, 23.4)
SPILLBACK_OCCUPANCY = 40.0  # % of the edge covered by vehicles: standing traffic


def report_tag(cfg: TwinConfig) -> str:
    """v2, v3 ...: suffix of the result files."""
    return cfg.raw.get("validation", {}).get("report", "v2")


def run(cfgfile: Path, seed: int, out: Path, scale: float = 1.0) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    (out / "add.xml").write_text(
        f'<additional><edgeData id="k" file="{out / "edge.xml"}" period="{PERIOD_S}" '
        'withInternal="true"/></additional>\n', "utf-8")  # fmt: skip
    cmd = ["sumo", "-c", str(cfgfile), "--seed", str(seed), "--scale", str(scale),
           "--additional-files", str(out / "add.xml"), "--statistic-output",
           str(out / "stats.xml"), "--duration-log.statistics", "true", "--no-step-log", "true",
           "--no-warnings", "true"]  # fmt: skip
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{cfgfile.name} seed {seed}: {r.stderr[-400:]}")
    return {"edge": out / "edge.xml", "stats": V.read_stats(out / "stats.xml")}


def mfd_points(ivs) -> list[tuple[float, float, float]]:
    """(interval begin, accumulation veh, production veh-km/h) of the whole network."""
    out = []
    for begin, edges in ivs:
        secs = sum(v.get("sampledSeconds", 0.0) for v in edges.values())
        dist = sum(v.get("sampledSeconds", 0.0) * v.get("speed", 0.0) for v in edges.values())
        out.append((begin, secs / PERIOD_S, dist / 1000 / (PERIOD_S / 3600)))
    return out


def critical_accumulation(points: list[tuple[float, float]], width: int = MFD_BIN_VEH) -> dict:
    """Accumulation with the highest mean production (bins of `width` vehicles, >= 3 points).
    `reached` is False when that is the last bin: production was still rising."""
    bins: dict[int, list[float]] = {}
    for n, p in points:
        bins.setdefault(int(n // width), []).append(p)
    rows = [(k * width + width / 2, statistics.mean(v), len(v))
            for k, v in sorted(bins.items()) if len(v) >= 3]  # fmt: skip
    if not rows:
        return {"vehicles": None, "production_veh_km_h": None, "reached": False, "bins": []}
    best = max(rows, key=lambda r: r[1])
    return {
        "vehicles": best[0],
        "production_veh_km_h": round(best[1]),
        "reached": best is not rows[-1],
        "bins": [[a, round(b), c] for a, b, c in rows],
    }


def spillback_edges(ivs, net) -> dict[str, int]:
    """Edges behind a light that stand full: edge -> number of 5-min intervals."""
    out: dict[str, int] = {}
    for _, edges in ivs:
        for e, v in edges.items():
            if e.startswith(":") or v.get("occupancy", 0.0) < SPILLBACK_OCCUPANCY:
                continue
            if net.getEdge(e).getFromNode().getType() == "traffic_light":
                out[e] = out.get(e, 0) + 1
    return out


def tekel_flows(cfg: TwinConfig) -> dict[str, Any] | None:
    """Measured range per camera edge over the recorded sessions (veh/h, 5-min bins)."""
    from corridor_twin import camera as C

    root = cfg.data_file("data/raw/tekel_flows")
    sessions = sorted(p for p in root.glob("*/") if (p / "flows_5min.jsonl").exists())
    if not sessions:
        return None
    out: dict[str, Any] = {}
    for s in sessions:
        series, _, _ = C.edge_series(C.read_bins(s), C.lane_edges())
        out[s.name] = {e: {"min": min(v), "max": max(v), "mean": round(sum(v) / len(v), 1)}
                       for e, v in series.items()}  # fmt: skip
    return out


def validate(cfg: TwinConfig, seeds: list[int], jobs: int = 12) -> dict[str, Any]:
    import sumolib
    from corridor_ai.congestion import kpi as K

    net = sumolib.net.readNet(str(cfg.net_out), withPrograms=True)
    targets = json.loads((cfg.generated_dir / "izum_targets.json").read_text("utf-8"))
    speeds = V.observed_speeds(cfg.data_file("data/raw/izbb-hiz-sure-verileri.xlsx"))
    segs = {k: V.segment_edges(net, spec) for k, spec in V.speed_segments(cfg.raw).items()}
    succ = {e.getID(): [o.getID() for o in e.getOutgoing()] for e in net.getEdges()}
    paths = Q.approach_paths(net, cfg.raw.get("validation", {}).get("approaches", []))
    maps: dict[str, dict[str, Any]] = {}  # speed maps of the first seed, both peaks
    work = cfg.work_dir / "validate"
    path = lambda n: cfg.scen_dir / n / f"{n}.sumocfg"  # noqa: E731
    tasks = [(n, s, 1.0) for n in cfg.scenarios for s in seeds]
    cal = cfg.raw["scenarios"]["seeds"]["calibration"]
    tasks += [("pm_peak_100", s, f) for s in cal for f in MFD_FACTORS]

    def one(t):
        n, s, f = t
        r = run(path(n), s, work / f"{n}_{s}_{f:g}", f)
        warm = int(cfg.raw["scenarios"]["warmup_s"])
        return t, r["stats"], K.read_edgedata(r["edge"], 0), warm, r["edge"]

    res: dict[str, Any] = {"seeds": seeds, "mfd_seeds": cal, "scenarios": {}}
    scan: list[tuple[float, float]] = []
    with ThreadPoolExecutor(jobs) as ex:
        for (n, s, _), stats, ivs, warm, edge in ex.map(one, tasks):
            pts = mfd_points(ivs)
            if s in cal:
                scan += [(a, p) for _, a, p in pts]
                continue
            meta = yaml.safe_load((cfg.scen_dir / n / "scenario.yaml").read_text("utf-8"))
            end = warm + meta["measure_s"]
            peak = [iv for iv in ivs if warm <= iv[0] < end]
            counts = {p["edge"]: p["vph"][meta["hour"]] for p in targets["points"].values()}
            seg = {}
            for (a, b), es in segs.items():
                # the cool-down is not part of the observed hour
                t = [K.walk_route(peak, es, {e: net.getEdge(e).getLength()
                                             / net.getEdge(e).getSpeed() for e in es})]  # fmt: skip
                km = sum(net.getEdge(e).getLength() for e in es) / 1000
                seg[f"{a} -> {b}"] = round(km / (statistics.mean(t[0]) / 3600), 1) if t[0] else None
            rings = K.frozen_rings(ivs, succ)
            head = {k: meta[k] for k in ("hour", "label", "description")}
            r = res["scenarios"].setdefault(n, head | {"runs": []})
            r["runs"].append({
                "seed": s,
                "flows": quarter_flows(peak, counts, cfg),
                "segment_kmh": seg,
                "network_kmh": round(K.network_totals(peak)["mean_speed_kmh"], 1),
                "teleport_share": stats["teleports"] / max(stats["inserted"], 1),
                "teleports": stats["teleports"],
                "backlog_end": stats["backlog"],
                "loaded": stats["loaded"],
                "spillback": spillback_edges(peak, net),
                "deadlocks": rings,
                "camera_vph": {e: sum(iv.get(e, {}).get("left", 0) for _, iv in peak)
                               / (meta["measure_s"] / 3600) for e in set(camera_edges())},
                "mfd": [[round(x, 1) for x in p] for p in pts],
            })  # fmt: skip
            if paths:
                r["runs"][-1]["queues"] = Q.approach_queues(peak, net, paths)
            if paths and s == seeds[0] and n in ("am_peak_100", "pm_peak_100"):
                maps[n] = {}
                for a, es in paths.items():
                    km = [0.0]
                    for e in es:
                        km.append(km[-1] + net.getEdge(e).getLength() / 1000)
                    minutes = [iv[0] / 60 for iv in ivs] + [ivs[-1][0] / 60 + PERIOD_S / 60]
                    maps[n][a] = {"km": km, "t": minutes, "v": Q.speed_map(ivs, net, es)}
            edge.unlink(missing_ok=True)
    res["critical"] = critical_accumulation(scan)
    res["mfd_scan"] = [[round(a), round(p)] for a, p in scan]
    res["tekel"] = tekel_flows(cfg)
    res["observed_speeds"] = {f"{a} -> {b} {t}": v for (a, b, t), v in speeds.items()}
    res["status"] = status(res)
    VALIDATION_DIR.mkdir(exist_ok=True)
    tag = report_tag(cfg)
    D.write_json(VALIDATION_DIR / f"results_{tag}.json", json.loads(json.dumps(res, default=str)))
    figures(res, cfg.name, tag)
    for n, m in maps.items():
        queue = res["scenarios"][n]["runs"][0]["queues"]
        longest = sorted(m, key=lambda a: -queue[a]["max_m"])[:4]
        out = VALIDATION_DIR / "figures" / f"{tag}_speedmap_{n}.png"
        source = f"Source: SUMO run of {cfg.name}, seed {seeds[0]}; 5-min means per street"
        Q.figure({a: m[a] for a in longest}, out, f"Speed on the longest queues, {n}", source)
    (cfg.work_dir / f"tables_{tag}.md").write_text(tables(res), "utf-8")  # for REPORT_v2.md
    return res


def camera_edges() -> list[str]:
    from corridor_twin import camera as C

    return list(C.lane_edges().values())


def quarter_flows(peak, counts: dict[str, float], cfg: TwinConfig) -> list[dict[str, Any]]:
    """Served flow and GEH per count point and 15 min (hourly rates)."""
    from corridor_twin import build_lp as B

    warm = int(cfg.raw["scenarios"]["warmup_s"])
    shape = B.shape(cfg)[warm // 900 :]
    rows = []
    for e, vph in counts.items():
        for q in range(4):
            part = [iv for b, iv in peak if warm + 900 * q <= b < warm + 900 * (q + 1)]
            got = 4 * sum(iv.get(e, {}).get("left", 0.0) for iv in part)
            want = vph * shape[q]
            rows.append({"edge": e, "quarter": q, "model_vph": got, "count_vph": round(want, 1),
                         "geh": round(V.geh(got, want), 2)})  # fmt: skip
    return rows


def status(res: dict[str, Any]) -> list[dict[str, Any]]:
    """Every calibration target with its measured value; nothing is rounded in our favour."""
    sc, out = res["scenarios"], []
    add = lambda t, want, got, ok: out.append(  # noqa: E731
        {"target": t, "wanted": want, "measured": got, "met": bool(ok)})  # fmt: skip
    for n in ("am_peak_100", "pm_peak_100", "offpeak"):
        g = [f["geh"] for r in sc[n]["runs"] for f in r["flows"]]
        src = "observed counts" if n == "am_peak_100" else "counts scaled by the daily profile"
        add(
            f"Counts, {n} ({src})",
            "GEH < 5 in >= 85 % of intervals",
            f"{V.geh_share(g):.0%}, mean GEH {statistics.mean(g):.1f}",
            V.geh_share(g) >= 0.85,
        )
    for snap, n in SNAPSHOTS.items():
        for key, obs in res["observed_speeds"].items():
            if not key.endswith(snap):
                continue
            seg = key[: -len(snap) - 1]
            got = [r["segment_kmh"].get(seg) for r in sc[n]["runs"]]
            got = [x for x in got if x]
            if got:
                m = statistics.mean(got)
                add(
                    f"Speed {seg} at {snap}",
                    f"{obs['speed_kmh']:.1f} km/h +-15 %",
                    f"{m:.1f} km/h ({100 * (m / obs['speed_kmh'] - 1):+.0f} %)",
                    abs(m / obs["speed_kmh"] - 1) <= 0.15,
                )
    for n, t in TOMTOM_KMH.items():
        m = statistics.mean(r["network_kmh"] for r in sc[n]["runs"])
        add(
            f"Network speed, {n} (city-wide sanity range)",
            f"{TOMTOM_RANGE[0]}-{TOMTOM_RANGE[1]} km/h (this hour: {t})",
            f"{m:.1f} km/h",
            TOMTOM_RANGE[0] <= m <= TOMTOM_RANGE[1],
        )
    for n in ("am_peak_100", "pm_peak_100"):
        m = statistics.mean(r["teleport_share"] for r in sc[n]["runs"])
        add(f"Teleports, {n}", "<= 1 % of vehicles", f"{m:.2%}", m <= 0.01)
        k = statistics.mean(len(r["spillback"]) for r in sc[n]["runs"])
        add(
            f"Visible spillback, {n}",
            "queues that fill the street behind a light",
            f"{k:.0f} streets",
            k > 0,
        )
        d = sum(bool(r["deadlocks"]) for r in sc[n]["runs"])
        add(f"Deadlocks, {n}", "none", f"{d} of {len(sc[n]['runs'])} runs", d == 0)
    if res["tekel"]:
        for s, edges in res["tekel"].items():
            for e, v in edges.items():
                m = statistics.mean(r["camera_vph"].get(e, 0) for r in sc["offpeak"]["runs"])
                add(
                    f"Tekel camera flow on {e}, session {s}",
                    f"{v['min']:.0f}-{v['max']:.0f} veh/h",
                    f"{m:.0f} veh/h (offpeak)",
                    v["min"] <= m <= v["max"],
                )
    return out


def tables(res: dict[str, Any]) -> str:
    rows = ["| Target | Wanted | Measured | Status |", "|---|---|---|---|"]
    rows += [f"| {s['target']} | {s['wanted']} | {s['measured']} | "
             f"{'met' if s['met'] else '**not met**'} |" for s in res["status"]]  # fmt: skip
    rows += ["", "| Scenario | Network km/h | Loaded | Still outside at the end | Teleports | "
             "Full streets behind lights | Runs with deadlock | Peak accumulation | "
             "Intervals above critical |", "|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    crit = res["critical"]["vehicles"] or math.inf
    for n, r in res["scenarios"].items():
        a = lambda k: statistics.mean(x[k] for x in r["runs"])  # noqa: B023, E731
        acc = [p[1] for x in r["runs"] for p in x["mfd"]]
        rows.append(
            f"| `{n}` | {a('network_kmh'):.1f} | {a('loaded'):.0f} | {a('backlog_end'):.0f} | "
            f"{a('teleport_share'):.2%} | "
            f"{statistics.mean(len(x['spillback']) for x in r['runs']):.0f} | "
            f"{sum(bool(x['deadlocks']) for x in r['runs'])}/{len(r['runs'])} | "
            f"{max(acc):.0f} | {sum(x > crit for x in acc) / len(acc):.0%} |")  # fmt: skip
    if "queues" in res["scenarios"]["pm_peak_100"]["runs"][0]:
        rows += ["", Q.table(res, ["am_peak_100", "pm_peak_100", "pm_peak_110", "offpeak"])]
    return "\n".join(rows) + "\n"


def figures(res: dict[str, Any], twin: str = "izmir_twin_v2", tag: str = "v2") -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir = VALIDATION_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    src = f"Source: SUMO runs of {twin}, seeds {res['seeds'][0]}-{res['seeds'][-1]}"
    crit = res["critical"]
    names = list(res["scenarios"])
    cols = 3
    fig, axes = plt.subplots(math.ceil(len(names) / cols), cols, figsize=(11, 8.5), sharex=True,
                             sharey=True, squeeze=False)  # fmt: skip
    for ax, n in zip(axes.flat, names, strict=False):
        ax.scatter(*zip(*res["mfd_scan"], strict=True), s=5, color="#c9c9c9", label="demand scan")
        for r in res["scenarios"][n]["runs"]:
            ax.plot([p[1] for p in r["mfd"]], [p[2] for p in r["mfd"]], color="#1f5fa8", lw=0.9,
                    alpha=0.7)  # fmt: skip
        if crit["vehicles"]:
            ax.axvline(crit["vehicles"], color="#b3261e", ls="--", lw=1)
        ax.set_title(n, fontsize=9)
    for ax in axes.flat[len(names) :]:
        ax.axis("off")
    for ax in axes[:, 0]:
        ax.set_ylabel("veh-km/h", fontsize=8)
    for ax in axes[-1]:
        ax.set_xlabel("vehicles in the network", fontsize=8)
    what = "production maximum" if crit["reached"] else "highest production seen (still rising)"
    fig.suptitle(f"Network MFD per scenario; dashed: {what}, {crit['vehicles']:.0f} vehicles",
                 fontsize=10)  # fmt: skip
    fig.text(0.01, 0.005, src + f"; grey: pm_peak_100 x {MFD_FACTORS[0]}-{MFD_FACTORS[-1]}, seeds "
             f"{res['mfd_seeds']}", fontsize=6, color="#555")  # fmt: skip
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(fig_dir / f"{tag}_mfd.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.2, 4.6))
    hi = 0.0
    for n, mk in (("am_peak_100", "o"), ("pm_peak_100", "s"), ("offpeak", "^")):
        f = [x for r in res["scenarios"][n]["runs"] for x in r["flows"]]
        lab = f"{n} ({'observed' if n[0] == 'a' else 'profile-scaled'})"
        xy = [[x[k] for x in f] for k in ("count_vph", "model_vph")]
        ax.scatter(*xy, marker=mk, alpha=0.6, s=18, label=lab)
        hi = max([hi] + [max(x["count_vph"], x["model_vph"]) for x in f])
    xs = [hi * 1.05 * k / 60 for k in range(61)]
    band = [5 * math.sqrt(x + 25 / 16) for x in xs]
    ax.plot(xs, xs, color="#888", lw=1)
    ax.fill_between(xs, [max(x - b, 0) for x, b in zip(xs, band, strict=True)],
                    [x + b for x, b in zip(xs, band, strict=True)], color="#ccc", alpha=0.4,
                    label="GEH < 5 (approx.)")  # fmt: skip
    ax.set_xlabel("Count (veh/h)")
    ax.set_ylabel("Served in the twin (veh/h, per 15 min)")
    ax.legend(fontsize=7)
    fig.text(0.01, 0.005, "Counts: IZUM (IZBB open data). " + src, fontsize=6, color="#555")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(fig_dir / f"{tag}_geh_scatter.png", dpi=130)
    plt.close(fig)
