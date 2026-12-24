"""Calibration sweep of izmir_twin_v2: Latin hypercube over driver and demand parameters.

    python -m corridor_twin --twin izmir_twin_v2 sweep --samples 40

Runs on the calibration seeds only. Every sample builds its own demand for the AM, PM and
off-peak hours on the frozen network, runs SUMO and scores the distance to the targets. The
choice is written into build_config.yaml by hand; validation uses other seeds (`validate`).
"""

from __future__ import annotations

import json
import math
import subprocess
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from corridor_twin import build_lp as B
from corridor_twin import demand as D
from corridor_twin import validate as V
from corridor_twin.config import TwinConfig
from corridor_twin.paths import VALIDATION_DIR
from corridor_twin.validate_v2 import report_tag

# Ranges: SUMO defaults and values used in published urban calibrations. tau >= step length.
RANGES = {
    "entry_load.am": (0.35, 0.8),
    "entry_load.pm": (0.45, 0.95),
    "entry_load.off_peak": (0.2, 0.7),
    "tau": (1.0, 1.4),
    "minGap": (1.5, 2.5),
    "sigma": (0.2, 0.6),
    "speedDev": (0.05, 0.2),
    "impatience": (0.0, 0.5),
    "jmTimegapMinor": (0.8, 1.5),
    "lcStrategic": (1.0, 3.0),
    "reroute_share": (0.0, 0.4),
}
# Stage 2: the part of the ranges where stage 1 (40 samples, seed 2000) came closest
RANGES_2 = {
    "entry_load.am": (0.35, 0.52),
    "entry_load.pm": (0.45, 0.65),
    "entry_load.off_peak": (0.25, 0.42),
    "tau": (1.0, 1.3),
    "minGap": (1.6, 2.4),
    "sigma": (0.2, 0.35),
    "speedDev": (0.05, 0.13),
    "impatience": (0.1, 0.5),
    "jmTimegapMinor": (0.9, 1.5),
    "lcStrategic": (1.5, 3.0),
    "reroute_share": (0.0, 0.1),
}
# v3: counts no longer hang on the entry load (`counts_over_entry_load`), so it is lower
RANGES_3 = {
    "entry_load.am": (0.05, 0.3),
    "entry_load.pm": (0.2, 0.45),
    "entry_load.off_peak": (0.1, 0.35),
    "tau": (1.0, 1.2),
    "minGap": (1.6, 2.4),
    "sigma": (0.2, 0.4),
    "speedDev": (0.05, 0.13),
    "impatience": (0.1, 0.5),
    "jmTimegapMinor": (0.9, 1.5),
    "lcStrategic": (1.5, 3.0),
    "reroute_share": (0.0, 0.3),
}
# v3, stage 4: around the best points of stage 3 (flows within GEH 5 at the highest congestion)
RANGES_4 = {
    "entry_load.am": (0.05, 0.2),
    "entry_load.pm": (0.2, 0.36),
    "entry_load.off_peak": (0.1, 0.25),
    "tau": (1.0, 1.16),
    "minGap": (1.65, 2.0),
    "sigma": (0.2, 0.3),
    "speedDev": (0.06, 0.1),
    "impatience": (0.3, 0.5),
    "jmTimegapMinor": (1.2, 1.5),
    "lcStrategic": (2.0, 2.6),
    "reroute_share": (0.0, 0.08),
}
HOUR_SCENARIO = {"am": "am_peak_100", "pm": "pm_peak_100", "off_peak": "offpeak"}
# IZBB snapshots on Marina -> Konak, both in the AM hour. The 19:05 snapshot (27.9 km/h) is for
# Konak -> Marina, where the twin has neither counts nor signals: it cannot calibrate anything.
# (The runs of 2026-12-19 scored it on Marina -> Konak by mistake; see REPORT_v2.md.)
SPEED_KMH = {"am": [26.0, 32.5]}
# TomTom Traffic Index 2025, Izmir, city-wide rush-hour speeds (sanity range, not a target).
NETWORK_KMH = {"am": 23.4, "pm": 17.3}


def latin_hypercube(n: int, seed: int, ranges=None) -> list[dict[str, float]]:
    import random

    rng = random.Random(seed)
    cols = {}
    ranges = ranges or RANGES
    for k, (lo, hi) in ranges.items():
        order = list(range(n))
        rng.shuffle(order)
        cols[k] = [lo + (hi - lo) * (i + rng.random()) / n for i in order]
    return [{k: round(cols[k][i], 3) for k in ranges} for i in range(n)]


def behaviour_of(p: dict[str, float]) -> dict[str, Any]:
    keys = ("tau", "minGap", "sigma", "speedDev", "impatience", "jmTimegapMinor", "lcStrategic")
    return {"common": {k: p[k] for k in keys if k in p},
            "reroute_share": p.get("reroute_share", 0.0), "reroute_s": 180}  # fmt: skip


def run_sumo(net: Path, routes: Path, out: Path, seed: int, end_s: int, teleport_s: int) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    (out / "add.xml").write_text(
        '<additional><edgeData id="d" file="edge.xml" period="900"/></additional>\n', "utf-8"
    )
    cmd = ["sumo", "-n", str(net), "-r", str(routes), "--seed", str(seed), "-e", str(end_s),
           "--time-to-teleport", str(teleport_s), "--additional-files", "add.xml",
           "--statistic-output", "stats.xml", "--duration-log.statistics", "true",
           "--no-step-log", "true", "--log", "log.txt"]  # fmt: skip
    r = subprocess.run(cmd, cwd=out, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{out}: {r.stderr[-400:]}")
    return out


def network_speed_kmh(edgedata: Path, warmup_s: float) -> float:
    t = d = 0.0
    for iv in ET.parse(edgedata).getroot().iter("interval"):
        if float(iv.get("begin")) < warmup_s:
            continue
        for e in iv.iter("edge"):
            s = float(e.get("sampledSeconds", 0))
            t += s
            d += s * float(e.get("speed", 0))
    return 3.6 * d / t if t else math.nan


def measure(out: Path, net, seg: list[str], counts: dict[str, float], warmup_s: int,
            hour_shape: list[float]) -> dict[str, Any]:  # fmt: skip
    ed = out / "edge.xml"
    st = V.read_stats(out / "stats.xml")
    rows = []
    for e, ivs in V.edge_intervals(ed, set(counts)).items():
        for k, iv in enumerate(i for i in ivs if i["begin"] >= warmup_s):
            rows.append(V.geh(iv["entered_vph"], counts[e] * hour_shape[k]))
    return {
        "geh_mean": sum(rows) / len(rows),
        "geh_below_5": V.geh_share(rows),
        "segment_kmh": V.segment_speed_kmh(ed, net, seg, warmup_s),
        "network_kmh": network_speed_kmh(ed, warmup_s),
        "teleport_share": st["teleports"] / max(st["inserted"], 1),
        "backlog_share": st["backlog"] / max(st["loaded"], 1),
    }


def score(res: dict[str, dict[str, Any]], backlog: float | None = None) -> float:
    """Sum of normalised misses; 0 = every target met. Weights: one unit per target met by
    exactly its tolerance (GEH 5, speed 15 %, teleports 1 %); the city-wide speed counts half.
    `backlog`: tolerated share of vehicles that never got in (v3: the queue must be on the road)."""
    s = 0.0
    for h, m in res.items():
        if h == "am":  # the only hour with observed counts
            s += 2 * m["geh_mean"] / 5
        else:
            s += m["geh_mean"] / 5
        if h in SPEED_KMH:
            miss = [abs(m["segment_kmh"] - v) / v / 0.15 for v in SPEED_KMH[h]]
            s += sum(miss) / len(miss)
        if h in NETWORK_KMH:
            s += 0.5 * abs(m["network_kmh"] - NETWORK_KMH[h]) / NETWORK_KMH[h] / 0.15
        s += max(m["teleport_share"] / 0.01 - 1, 0)
        if backlog:
            s += max(m["backlog_share"] / backlog - 1, 0)
    return round(s, 3)


def prepare(cfg: TwinConfig) -> B.Twin:
    import sumolib

    from corridor_twin import od as O

    if not cfg.net_out.exists():
        raise FileNotFoundError("run `build` first")
    net = sumolib.net.readNet(str(cfg.net_out), withPrograms=True)
    routes, entries = O.candidate_routes(net, strict=B.strict_cordon(cfg))
    targets = json.loads((cfg.generated_dir / "izum_targets.json").read_text("utf-8"))
    return B.Twin(cfg, net, cfg.net_out, routes, entries, targets, B.bus_stops(cfg, net))


def sweep(cfg: TwinConfig, samples: int, seeds: list[int], jobs: int, lhs_seed: int = 7,
          points: list[dict[str, float]] | None = None, tag: str = "",
          ranges: dict | None = None) -> list[dict]:  # fmt: skip
    tw = prepare(cfg)
    # next to the build folder, not in it: a rebuild empties that one
    work = cfg.work_dir.parent / f"sweeps_{cfg.name}" / f"sweep{tag}"
    work.mkdir(parents=True, exist_ok=True)
    sc = cfg.raw["scenarios"]
    warm, end_s = int(sc["warmup_s"]), int(sc["warmup_s"]) + int(sc["hour_s"])
    hour_shape = B.shape(cfg)[warm // 900 :]
    seg = V.segment_edges(tw.net, V.speed_segments(cfg.raw)[("Marina Kavşağı", "Konak Pier")])
    params = points or latin_hypercube(samples, lhs_seed, ranges)
    tasks = []
    for i, p in enumerate(params):
        if "kerb_every_s" in p:
            cfg.raw["kerb_stops"]["every_s"] = p["kerb_every_s"]
        for h, scen in HOUR_SCENARIO.items():
            load = p.get(f"entry_load.{h}", cfg.raw["demand"]["entry_load"][h])
            od = B.solve_hour(cfg, tw.net, tw.routes, tw.entries, tw.targets, h, entry_load=load)
            f = work / f"p{i:03d}_{h}.rou.xml"
            f.write_text(B.scenario_xml(tw, scen, cfg.scenarios[scen], od, behaviour_of(p)),
                         "utf-8")  # fmt: skip
            tasks += [(i, h, f, s) for s in seeds]
    print(f"{len(tasks)} runs, {jobs} at a time", flush=True)

    def one(t):
        i, h, f, s = t
        return run_sumo(tw.net_file, f, work / f"p{i:03d}_{h}_s{s}", s, end_s,
                        int(sc["time_to_teleport_s"]))  # fmt: skip

    with ThreadPoolExecutor(jobs) as ex:
        outs = list(ex.map(one, tasks))
    by: dict[int, dict[str, list[dict]]] = {}
    for (i, h, _, _), o in zip(tasks, outs, strict=True):
        counts = {p["edge"]: p["vph"][h] for p in tw.targets["points"].values()}
        by.setdefault(i, {}).setdefault(h, []).append(
            measure(o, tw.net, seg, counts, warm, hour_shape)
        )
    rows = []
    for i, hs in by.items():
        res = {h: {k: sum(m[k] for m in ms) / len(ms) for k in ms[0]} for h, ms in hs.items()}
        rows.append(
            {
                "id": i,
                "score": score(res, cfg.raw.get("validation", {}).get("max_backlog_share")),
                "params": params[i],
                "hours": res,
            }
        )
    rows.sort(key=lambda r: r["score"])
    out = {"seeds": seeds, "ranges": None if points else ranges or RANGES, "rows": rows}
    D.write_json(work / "results.json", out)
    D.write_json(
        VALIDATION_DIR / f"calibration_{report_tag(cfg)}{tag}.json", out
    )  # committed evidence
    return rows
