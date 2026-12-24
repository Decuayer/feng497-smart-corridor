"""Camera-calibrated scenarios of izmir_twin_v2.

    python -m corridor_twin --twin izmir_twin_v2 camera ../data/raw/tekel_flows/<session>

v1 added vehicles with calibrators on top of the traffic that was already there, so a street
could only get busier (Talatpasa: 980 veh/h in the model, 344 counted). Here the camera counts
enter the O/D programme like the IZUM counts: a count is a target and a ceiling, so the
programme also takes traffic away. The other counts and entries keep the hour's values.

Camera counts set only how many vehicles enter the simulation. They never reach a controller.

ASSUMPTIONS: the session mean is imposed (the 5-min variation is reported, not imposed); the
vehicle mix stays the twin's; the hour profile is the one nearest to the session's clock time.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from corridor_twin import build_lp as B
from corridor_twin import camera as C
from corridor_twin import od as O
from corridor_twin import scenarios as S
from corridor_twin import validate as V
from corridor_twin import validate_v2 as W
from corridor_twin.config import TwinConfig


def build_camera_lp(
    cfg: TwinConfig, session: Path, seeds: list[int], net_counts: bool = False, log=print
) -> dict[str, Any]:
    if any(1000 <= x <= 1011 for x in seeds):
        raise ValueError("seeds 1000-1011 are held out for the final evaluation")
    bins = C.read_bins(session)
    if not bins:
        raise ValueError(f"{session}: no 5-min bins")
    start = datetime.fromisoformat(bins[0]["bin_start"].replace("Z", "+00:00")).astimezone(C.IST)
    name, hour = C.scenario_name(session, start), C.hour_for(start)
    series, classes, filled = C.edge_series(bins, C.lane_edges(), net_counts)
    mean = {e: sum(v) / len(v) for e, v in series.items()}
    tw = B.load_twin(cfg)
    covered = {e for r in tw.routes for e in r}
    for e in mean:
        if e not in covered:
            tw.routes = sorted({*tw.routes, *O.routes_via(tw.net, e, tw.entries)})
    plain = O.edge_flow(B.solve_hour(cfg, tw.net, tw.routes, tw.entries, tw.targets, hour))
    od = B.solve_hour(cfg, tw.net, tw.routes, tw.entries, tw.targets, hour, extra_counts=mean)
    planned = O.edge_flow(od)
    spec = {"label": f"camera-calibrated {start:%Y-%m-%d %H:%M}", "hour": hour}
    sc = cfg.raw["scenarios"]
    warm, end_s = int(sc["warmup_s"]), B.horizon_s(cfg)
    meta = {
        "description": f"Traffic counted by the Tekel camera on {start:%d %B %Y} from {start:%H:%M}"
        ", set into the model.",
        "hour": hour, "clock": [f"{start:%H:%M}", "session"], "warmup_s": warm,
        "measure_s": int(sc["hour_s"]), "cooldown_s": int(sc.get("cooldown_s", 0)),
        "demand_factor": 1.0, "observed_scale": 1.0,
        "time_to_teleport_s": int(sc["time_to_teleport_s"]), "seeds": sc["seeds"],
        "camera": {"camera_id": bins[0].get("camera_id", "tekel-meydani"), "session": session.name,
                   "bins": len(bins), "filled_bins": filled, "edges": sorted(mean)},
    }  # fmt: skip
    xml = B.scenario_xml(tw, name, spec, od, cfg.raw["behaviour"])
    folder = cfg.scen_dir / name
    S.write_scenario(folder, name, spec["label"], xml, None, end_s, meta, twin=cfg.name,
                     teleport_s=meta["time_to_teleport_s"])  # fmt: skip
    from corridor_ai.congestion import kpi as K

    rows = []
    for seed in seeds:
        r = W.run(folder / f"{name}.sumocfg", seed, cfg.work_dir / "camera" / f"{name}_{seed}")
        for begin, iv in K.read_edgedata(r["edge"], warm):
            if begin >= warm + meta["measure_s"]:
                break
            for e, want in mean.items():
                got = iv.get(e, {}).get("left", 0.0) * 3600 / W.PERIOD_S
                row = {"seed": seed, "edge": e, "begin_s": begin, "model_vph": got}
                rows.append(
                    row | {"counted_vph": round(want, 1), "geh": round(V.geh(got, want), 2)}
                )
    share = V.geh_share([r["geh"] for r in rows])
    result = {
        "scenario": name, "session": session.name, "hour_profile": hour,
        "counts": "inbound - outbound" if net_counts else "inbound",
        "start_local": start.isoformat(timespec="minutes"),
        "edges": {e: {"counted_mean_vph": round(v, 1), "counted_min_vph": min(series[e]),
                      "counted_max_vph": max(series[e]),
                      "planned_without_camera_vph": round(plain.get(e, 0.0), 1),
                      "planned_with_camera_vph": round(planned.get(e, 0.0), 1),
                      "model_mean_vph": round(sum(r["model_vph"] for r in rows if r["edge"] == e)
                                              / max(sum(r["edge"] == e for r in rows), 1), 1),
                      "classes": classes.get(e, {})} for e, v in mean.items()},
        "filled_bins": filled, "geh_bins": len(rows), "geh_share_below_5": round(share, 3),
        "geh_target_met": share >= 0.85, "seeds": seeds, "rows": rows,
    }  # fmt: skip
    (folder / "calibration.json").write_text(json.dumps(result, indent=1) + "\n", "utf-8")
    log(f"{name}: GEH < 5 in {share:.0%} of {len(rows)} 5-min bins; {json.dumps(result['edges'])}")
    return result
