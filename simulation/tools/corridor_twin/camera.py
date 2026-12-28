"""Camera-calibrated scenario from one recorded Tekel session (ADR 0008: demand only).

    python -m corridor_twin camera ../data/raw/tekel_flows/<session> [--seeds 3000 3001 3002]

Reads the session's 5-min flow bins (`flows_5min.jsonl`, written by `corridor_edge flows`),
maps the camera's count lanes to SUMO edges (shared/contracts/registry/lane_map.json, the
alsancak_station approaches seen by tekel-meydani) and builds the scenario
`camera_calibrated_<YYYYMMDD>_<session>`: the observed edges follow the measured 5-min flows,
every other entry keeps the IZUM profile of the matching hour. It then runs SUMO and compares
the simulated flow on the observed edges with the target per 5-min bin (GEH, hourly rates).

Camera counts set only how many vehicles enter the simulation. They never reach a controller.

ASSUMPTIONS (in calibration.json and the report):
- The measured flows are imposed as measured (`--scale 1.0`, default). The cordon counts are
  scaled down by `observed_scale` because the twin cannot carry them, but on the camera's edges
  the twin already carries flows of the measured order (about 1,000 veh/h on Talatpasa inbound
  at the am hour), so a scaled target would ask for less than the network delivers there. GEH is
  reported against the target and against the raw measurement (equal at scale 1.0).
- The twin keeps its fixed vehicle mix; the measured class shares are reported, not imposed.
- A bin with too little observed time (flow null) takes the mean of the usable bins; the warm-up
  interval takes the first usable bin; after the session the last bin is held.
- Hour of the IZUM profile from the session's start (Istanbul time): 06:30-10:00 am,
  16:00-19:00 pm, otherwise off_peak.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from corridor_twin import demand as D
from corridor_twin import scenarios as S
from corridor_twin.config import TwinConfig
from corridor_twin.paths import NET_DIR, REPO, SCEN_DIR

LANE_MAP = REPO / "shared" / "contracts" / "registry" / "lane_map.json"
CAMERA_INTERSECTION = "alsancak_station"  # tekel-meydani looks at its north-east approaches
IST = ZoneInfo("Europe/Istanbul")
BIN_S = 300


def read_bins(session: Path) -> list[dict[str, Any]]:
    path = session / "flows_5min.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"{path}: count the session first (corridor_edge flows)")
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def lane_edges(lane_map: Path = LANE_MAP) -> dict[str, str]:
    """Camera lane id -> SUMO edge, from the contract registry."""
    data = json.loads(lane_map.read_text("utf-8"))["intersections"][CAMERA_INTERSECTION]
    return {lane: v["sumo_lane_id"].rsplit("_", 1)[0] for lane, v in data.items()}


def edge_series(
    bins: list[dict[str, Any]], lanes: dict[str, str], net_counts: bool = False
) -> tuple[dict[str, list[float]], dict[str, dict[str, int]], list[int]]:
    """Per SUMO edge: veh/h per bin (unusable bins filled with the mean of the usable ones),
    vehicles per class over the session, and the indices of the filled bins. `net_counts` takes the
    crossings against the one-way lane off: they come from vehicles that wait on the count line."""
    series: dict[str, list[float | None]] = {}
    classes: dict[str, dict[str, int]] = {}
    filled: list[int] = []
    for k, b in enumerate(bins):
        per_edge: dict[str, float | None] = {}
        for lane in b["lanes"]:
            edge = lanes.get(lane["id"])
            if edge is None:
                continue
            f = lane.get("flow_veh_h")
            if net_counts and f:
                f *= max(0, lane["inbound"] - lane["outbound"]) / lane["inbound"]
            if f is None:  # too little observed time in this bin: the edge's bin is unknown
                per_edge[edge] = None
            elif per_edge.get(edge, 0.0) is not None:
                per_edge[edge] = per_edge.get(edge, 0.0) + f
            for c, n in lane.get("inbound_by_class", {}).items():
                classes.setdefault(edge, {}).setdefault(c, 0)
                classes[edge][c] += int(n)
        if any(v is None for v in per_edge.values()):
            filled.append(k)
        for edge, v in per_edge.items():
            series.setdefault(edge, []).append(v)
    out: dict[str, list[float]] = {}
    for edge, vals in series.items():
        usable = [v for v in vals if v is not None]
        if not usable:
            raise ValueError(f"edge {edge}: no usable 5-min bin in the session")
        mean = sum(usable) / len(usable)
        out[edge] = [mean if v is None else float(v) for v in vals]
    return out, classes, filled


def hour_for(start_local: datetime) -> str:
    hm = start_local.hour * 60 + start_local.minute
    if 6 * 60 + 30 <= hm < 10 * 60:
        return "am"
    if 16 * 60 <= hm < 19 * 60:
        return "pm"
    return "off_peak"


def scenario_name(session: Path, start_local: datetime) -> str:
    label = session.name.split("_", 1)[1] if "_" in session.name else session.name
    label = "".join(ch for ch in label.lower() if ch.isalnum() or ch == "_")[:20] or "session"
    return f"camera_calibrated_{start_local:%Y%m%d}_{label}"


def build_camera(
    cfg: TwinConfig,
    session: Path,
    seeds: list[int],
    out_root: Path | None = None,
    scale: float = 1.0,
    log=print,
) -> dict[str, Any]:
    import sumolib

    from corridor_twin import validate as V
    from corridor_twin.build import hour_scale, obs_scale

    bins = read_bins(session)
    if not bins:
        raise ValueError(f"{session}: no 5-min bins")
    start = datetime.fromisoformat(bins[0]["bin_start"].replace("Z", "+00:00")).astimezone(IST)
    name = scenario_name(session, start)
    hour = hour_for(start)
    raw, classes, filled = edge_series(bins, lane_edges())
    warmup_s = int(cfg.raw["scenarios"]["warmup_s"])
    lead = max(1, warmup_s // BIN_S)  # the warm-up intervals take the first bin
    target = {e: [v * scale for v in vals] for e, vals in raw.items()}
    series = {e: [vals[0]] * lead + vals for e, vals in target.items()}
    work = cfg.work_dir
    initial_net, cand = work / "initial.net.xml.gz", work / "candidates.rou.xml"
    if not (initial_net.exists() and cand.exists()):
        raise FileNotFoundError("run `python -m corridor_twin build` first (needs its cache)")
    log(f"{name}: {len(bins)} bins from {start:%Y-%m-%d %H:%M} Istanbul, IZUM hour {hour}, "
        f"camera scale {scale:g}, edges {sorted(raw)}")  # fmt: skip
    initial = sumolib.net.readNet(str(initial_net), withPrograms=True)
    net_file = NET_DIR / cfg.raw["outputs"]["net"]
    h = D.build_hour(
        cfg, initial, net_file, cand, D.izum_targets(cfg), hour, work / f"{name}.rou.xml",
        label=f"{name} (camera tekel-meydani + IZUM {hour})", entry_scale=hour_scale(cfg, hour),
        obs_scale=obs_scale(cfg, hour), series=series, interval_s=BIN_S,
    )  # fmt: skip
    xml = S.sort_by_depart(h.routes_file.read_text("utf-8"))
    sc = cfg.raw["scenarios"]
    end_s = warmup_s + int(sc["hour_s"])
    entry_total = sum(v for k, v in h.counts.items() if k not in h.targets)
    observed_vph = sum(sum(v) / len(v) for v in target.values())
    meta = {
        "hour": hour, "clock": [f"{start:%H:%M}", "session"], "warmup_s": warmup_s,
        "measure_s": int(sc["hour_s"]), "entry_scale": hour_scale(cfg, hour),
        "observed_scale": obs_scale(cfg, hour), "camera_scale": scale,
        "seeds": {"train": [0, 1, 2], "eval": list(range(1000, 1010))},
        "camera": {"camera_id": bins[0].get("camera_id", "tekel-meydani"),
                   "session": session.name, "bins": len(bins), "filled_bins": filled,
                   "edges": sorted(raw)},
    }  # fmt: skip
    scen_dir = (out_root or SCEN_DIR) / name
    S.write_scenario(scen_dir, name, f"camera-calibrated {start:%Y-%m-%d %H:%M}", xml, None,
                     end_s, meta)  # fmt: skip

    # GEH per 5-min bin on the observed edges (hourly rates), after the warm-up
    rows = []
    for seed in seeds:
        res = V.run(scen_dir / f"{name}.sumocfg", seed, work / "camera" / name, period_s=BIN_S)
        for edge, ivs in V.edge_intervals(res["edgedata"], set(target)).items():
            for iv in ivs:
                k = int(iv["begin"] // BIN_S) - lead
                if iv["begin"] < warmup_s or k >= len(target[edge]):
                    continue
                rows.append({
                    "seed": seed, "edge": edge, "bin": k, "model_vph": round(iv["entered_vph"], 1),
                    "target_vph": round(target[edge][k], 1), "measured_vph": round(raw[edge][k], 1),
                    "geh_target": round(V.geh(iv["entered_vph"], target[edge][k]), 2),
                    "geh_measured": round(V.geh(iv["entered_vph"], raw[edge][k]), 2),
                })  # fmt: skip
    share_t = V.geh_share([r["geh_target"] for r in rows])
    share_m = V.geh_share([r["geh_measured"] for r in rows])
    result = {
        "scenario": name,
        "session": session.name,
        "start_local": start.isoformat(timespec="minutes"),
        "hour_profile": hour,
        "camera_scale": scale,
        "cordon_observed_scale": obs_scale(cfg, hour),
        "edges": {e: {"measured_mean_vph": round(sum(v) / len(v), 1),
                      "target_mean_vph": round(sum(target[e]) / len(target[e]), 1),
                      "classes": classes.get(e, {})} for e, v in raw.items()},  # fmt: skip
        "filled_bins": filled,
        "share_of_entering_demand_observed": round(observed_vph / max(entry_total, 1e-9), 4),
        "geh_bins": len(rows),
        "geh_share_below_5_vs_target": round(share_t, 3),
        "geh_share_below_5_vs_measured": round(share_m, 3),
        "geh_target_met": share_t >= 0.85,
        "seeds": seeds,
        "rows": rows,
        "assumptions": [
            f"measured flows imposed at scale {scale:g} (cordon counts use observed_scale "
            f"{obs_scale(cfg, hour):g})",
            "fixed vehicle mix; measured class shares reported, not imposed",
            "unusable bins filled with the mean of the usable bins; warm-up takes the first bin",
            "GEH on hourly rates of 5-min bins",
        ],
    }
    (scen_dir / "calibration.json").write_text(json.dumps(result, indent=1) + "\n", "utf-8")
    log(f"{name}: GEH < 5 in {share_t:.0%} of {len(rows)} bins vs target "
        f"({share_m:.0%} vs the raw measurement); camera sets "
        f"{result['share_of_entering_demand_observed']:.1%} of the entering demand")  # fmt: skip
    return result
