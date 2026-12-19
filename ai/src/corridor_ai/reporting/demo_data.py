"""Data for the dashboard's replay and green-wave tabs (SIMULATION output, gitignored).

    python -m corridor_ai.reporting.demo_data replay --controllers fixed_time dqn
    python -m corridor_ai.reporting.demo_data greenwave

replay: the same twin scenario and seed under two controllers, every vehicle's position once a
second over a window after the warm-up, plus the road polylines of the area. Each vehicle is
[id, x, y, stopped] (a small integer id, so the dashboard can move it smoothly between seconds;
positions in whole metres from the area's corner). Written as gzipped JSON to
dashboard/public/data/replay.json.gz.

greenwave: one ambulance on the corridor route twice, with the green wave (its V2I requests
verified, as the backend does) and without (requests ignored), same seed and traffic. Every
second: the ambulance's distance along the route and, for each light on the route, the state of
the signal it faces. Written to dashboard/public/data/greenwave.json.

Both run the twin with the ai-bridge's own code (Bridge), so the dashboard shows what the
live demo runs. Simulation only.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import json
import os
from pathlib import Path
from typing import Any

from corridor_ai.common.paths import AI_DIR

OUT_DIR = AI_DIR.parent / "dashboard" / "public" / "data"  # --out changes it
KEYS = {"ambulance-sim-01": bytes(32), "firetruck-sim-01": bytes(32)}  # simulation only


def _bridge(fixture: str, controller: str, horizon_s: int, emergency: bool):
    from corridor_ai.bridge.runner import Bridge
    from corridor_ai.common.config import load_experiment_config
    from corridor_ai.common.registry import load_fixture

    cfg = load_experiment_config(
        "ai/configs/emergency.yaml",
        overrides={"sim.horizon_s": horizon_s, "sim.write_tripinfo": False,
                   "emergency.ev_count": 0, "emergency.enabled": emergency},
    )  # fmt: skip
    ck = {k: os.environ.get(f"AI_CHECKPOINT_{k.upper()}") for k in ("dqn", "ippo")}
    ck = {k: v for k, v in ck.items() if v} or _default_checkpoints()
    return Bridge(load_fixture(fixture), cfg, controller, KEYS, ck), cfg


def _default_checkpoints() -> dict[str, str]:
    base = AI_DIR / "checkpoints"
    out = {"dqn": base / "dqn/izmir_twin_v1/twin1_dqn_seed0/model_final.pt",
           "ippo": base / "ppo_ippo/izmir_twin_v1/twin1_ppo_seed0/model_final.pt"}  # fmt: skip
    return {k: str(v) for k, v in out.items() if v.exists()}


def _area(fixture: str, margin_m: float = 250.0) -> tuple[list[float], list[list[int]]]:
    """Bounding box of the corridor route plus a margin, and the road polylines inside it."""
    import sumolib

    from corridor_ai.common.registry import load_fixture

    fx = load_fixture(fixture)
    net = sumolib.net.readNet(str(fx.net))
    pts = [p for e in fx.corridor_edges for p in net.getEdge(e).getShape()]
    x0, y0 = min(p[0] for p in pts) - margin_m, min(p[1] for p in pts) - margin_m
    x1, y1 = max(p[0] for p in pts) + margin_m, max(p[1] for p in pts) + margin_m
    roads = []
    for e in net.getEdges():
        if e.getFunction() == "internal":
            continue
        shape = e.getShape()
        if not any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in shape):
            continue
        roads.append([v for x, y in shape for v in (round(x - x0), round(y - y0))])
    return [x0, y0, x1, y1], roads


def replay(fixture: str, controllers: list[str], seed: int, start_s: int, window_s: int) -> Path:
    bbox, roads = _area(fixture)
    x0, y0, x1, y1 = bbox
    runs: dict[str, Any] = {}
    for ctrl in controllers:
        b, cfg = _bridge(fixture, ctrl, start_s + window_s + 60, emergency=False)
        b.start(seed)
        api = b.sim.api
        frames, halted, mean_speed, ids = [], [], [], {}
        try:
            while b.sim.time_s < cfg.sim.warmup_s + start_s:
                b.step()
            for _ in range(window_s):
                b.step()
                flat, stopped, speeds = [], 0, []
                for v in api.vehicle.getIDList():
                    x, y = api.vehicle.getPosition(v)
                    if not (x0 <= x <= x1 and y0 <= y <= y1):
                        continue
                    sp = api.vehicle.getSpeed(v)
                    vid = ids.setdefault(v, len(ids))
                    flat += [vid, round(x - x0), round(y - y0), 1 if sp < 0.5 else 0]
                    stopped += sp < 0.5
                    speeds.append(sp)
                frames.append(flat)
                halted.append(stopped)
                mean_speed.append(round(3.6 * sum(speeds) / max(len(speeds), 1), 1))
            runs[ctrl] = {"controller_used": b.active, "frames": frames, "halted": halted,
                          "mean_speed_kmh": mean_speed}  # fmt: skip
        finally:
            stats = b.close()
        runs[ctrl]["safety_violations"] = int(stats.get("safety_violations", 0))
    out = {
        "meta": {"fixture": fixture, "seed": seed, "start_s": start_s, "window_s": window_s,
                 "size_m": [round(x1 - x0), round(y1 - y0)], "controllers": controllers,
                 "source": f"SUMO digital twin {fixture} (simulation), ai-bridge code; "
                           "generated by corridor_ai.reporting.demo_data"},
        "roads": roads,
        "runs": runs,
    }  # fmt: skip
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / "replay.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    print(f"written {path} ({path.stat().st_size / 1e6:.1f} MB)")
    return path


def _verify(request_id: str, raw: dict) -> dict:
    """What the backend does with a V2I frame after checking its HMAC (simulation keys)."""
    from corridor_ai.bridge.messages import build

    frame = json.loads(base64.b64decode(raw["frame"]))
    keys = ("request_id", "vehicle_id", "vehicle_type", "request_type", "priority")
    body = {k: frame[k] for k in keys} | {
        "channel": raw["channel"],
        "auth": {"verified": True, "method": "hmac_sha256", "verified_by": "backend"},
    }
    return build("emergency_request", body, correlation_id=request_id)


def _route_lights(api, route: list[str], lengths: list[float]) -> list[dict]:
    """Lights on the route: link index the vehicle uses and the distance of the stop line."""
    out, pos = [], 0.0
    nxt = {route[i]: route[i + 1] for i in range(len(route) - 1)}
    for i, edge in enumerate(route):
        pos += lengths[i]
        for tls in api.trafficlight.getIDList():
            for idx, links in enumerate(api.trafficlight.getControlledLinks(tls)):
                for inl, outl, _ in links:
                    if inl.rsplit("_", 1)[0] == edge and outl.rsplit("_", 1)[0] == nxt.get(edge):
                        if not any(o["tls"] == tls and o["edge"] == edge for o in out):
                            out.append({"tls": tls, "edge": edge, "index": idx,
                                        "pos_m": round(pos, 1)})  # fmt: skip
    return out


def _route_pos(api, ev: str, start: dict[str, float], last: float) -> float:
    """Distance along the route as the lights count it: the sum of the edge lengths before the
    vehicle's edge plus its position on that edge. Inside a junction (internal lanes are not
    counted in the light positions) or off the route, the last value is kept."""
    road = api.vehicle.getRoadID(ev)
    if road in start:
        return max(last, start[road] + api.vehicle.getLanePosition(ev))
    return last


def greenwave(fixture: str, controller: str, seed: int, depart_after_s: int) -> Path:
    from corridor_ai.common.registry import load_fixture

    fx = load_fixture(fixture)
    route = list(fx.corridor_edges)
    runs, lights = {}, None
    for label, answer in (("without", False), ("with", True)):
        b, cfg = _bridge(fixture, controller, depart_after_s + 900, emergency=True)
        b.start(seed)
        api = b.sim.api
        try:
            lengths = [api.lane.getLength(f"{e}_0") for e in route]
            lights = lights or _route_lights(api, route, lengths)
            start = {e: sum(lengths[:i]) for i, e in enumerate(route)}
            while b.sim.time_s < cfg.sim.warmup_s + depart_after_s:
                b.step()
            ev = b.add_emergency("ambulance")
            t0, traj, states, seen = b.sim.time_s, [], {li["tls"]: [] for li in lights}, False
            pos = 0.0
            while b.sim.time_s < t0 + 900:
                o = b.step()
                if answer:
                    for rid, raw in o.frames:
                        b.emergency(_verify(rid, raw))
                ids = set(api.vehicle.getIDList())
                if ev in ids:
                    seen = True
                    pos = _route_pos(api, ev, start, pos)
                    traj.append([round(b.sim.time_s - t0), round(pos, 1)])
                elif seen:
                    break
                for li in lights:
                    s = api.trafficlight.getRedYellowGreenState(li["tls"])
                    states[li["tls"]].append(s[li["index"]] if li["index"] < len(s) else "?")
            runs[label] = {"trajectory": traj, "states": {k: "".join(v) for k, v in
                                                          states.items()},
                           "transit_s": traj[-1][0] - traj[0][0] if traj else None}  # fmt: skip
        finally:
            stats = b.close()
        runs[label]["safety_violations"] = int(stats.get("safety_violations", 0))
    out = {"meta": {"fixture": fixture, "controller": controller, "seed": seed,
                    "route": fx.kpi_route if hasattr(fx, "kpi_route") else "corridor",
                    "route_length_m": round(sum(lengths), 1),
                    "source": f"SUMO digital twin {fixture} (simulation); one ambulance, "
                              "same seed with and without the green wave; generated by "
                              "corridor_ai.reporting.demo_data"},
           "lights": lights, "runs": runs}  # fmt: skip
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / "greenwave.json"
    path.write_text(json.dumps(out, separators=(",", ":")), "utf-8")
    print(f"written {path}: transit without {runs['without']['transit_s']} s, "
          f"with {runs['with']['transit_s']} s")  # fmt: skip
    return path


def refuse_held_out(ap: argparse.ArgumentParser, seed: int) -> None:
    """Illustrations never open the test seeds of the registered evaluation."""
    from corridor_ai.congestion.evaluate import TEST_SEEDS

    if seed in TEST_SEEDS:
        ap.error(f"seed {seed} is held out for the final evaluation; use 2000-2002")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("what", choices=("replay", "greenwave", "all"))
    ap.add_argument("--fixture", default="izmir_twin_v2_pm_peak_100")
    ap.add_argument("--controllers", nargs=2, default=["fixed_time", "dqn"])
    ap.add_argument("--controller", default="max_pressure", help="greenwave base controller")
    ap.add_argument("--seed", type=int, default=2000, help="a tuning seed: an illustration")
    ap.add_argument("--start", type=int, default=600, help="replay: seconds after the warm-up")
    ap.add_argument("--window", type=int, default=300, help="replay: seconds recorded")
    ap.add_argument("--out", type=Path, default=None, help="output folder (default: dashboard)")
    args = ap.parse_args(argv)
    refuse_held_out(ap, args.seed)
    if args.out:
        global OUT_DIR
        OUT_DIR = args.out
    if args.what in ("replay", "all"):
        replay(args.fixture, args.controllers, args.seed, args.start, args.window)
    if args.what in ("greenwave", "all"):
        greenwave(args.fixture, args.controller, args.seed, 300)


if __name__ == "__main__":
    main()
