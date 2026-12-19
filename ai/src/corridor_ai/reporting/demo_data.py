"""Ambulance recording for the dashboard's green-wave tab (SIMULATION output, gitignored).

    python -m corridor_ai.reporting.demo_data greenwave

One ambulance on the corridor route twice, with the green wave (its V2I requests verified, as the
backend does) and without (requests ignored), same seed and traffic. Every second: the
ambulance's distance along the route and the state of the signal it faces on each approach of the
route (by edge: a light can be on the route twice). Written to
dashboard/public/data/greenwave.json.

It runs the twin with the code and the settings of the live ai-bridge, so the dashboard shows what
the live demo does. The before/after replay is made by reporting.replay_v2. Simulation only.
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

from corridor_ai.common.paths import AI_DIR

OUT_DIR = AI_DIR.parent / "dashboard" / "public" / "data"  # --out changes it
KEYS = {"ambulance-sim-01": bytes(32), "firetruck-sim-01": bytes(32)}  # simulation only


def _bridge(fixture: str, controller: str, horizon_s: int):
    from corridor_ai.bridge.runner import Bridge, live_overrides
    from corridor_ai.common.config import load_experiment_config
    from corridor_ai.common.registry import load_fixture

    cfg = load_experiment_config(
        "ai/configs/emergency.yaml",
        overrides={**live_overrides(), "sim.horizon_s": horizon_s, "emergency.ev_count": 0},
    )
    return Bridge(load_fixture(fixture), cfg, controller, KEYS, {}), cfg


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
        b, cfg = _bridge(fixture, controller, depart_after_s + 900)
        b.start(seed)
        api = b.sim.api
        try:
            lengths = [api.lane.getLength(f"{e}_0") for e in route]
            lights = lights or _route_lights(api, route, lengths)
            start = {e: sum(lengths[:i]) for i, e in enumerate(route)}
            while b.sim.time_s < cfg.sim.warmup_s + depart_after_s:
                b.step()
            ev = b.add_emergency("ambulance")
            t0, traj, states, seen = b.sim.time_s, [], {li["edge"]: [] for li in lights}, False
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
                    states[li["edge"]].append(s[li["index"]] if li["index"] < len(s) else "?")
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
    ap.add_argument("what", choices=("greenwave",))
    ap.add_argument("--fixture", default="izmir_twin_v2_pm_peak_100")
    ap.add_argument("--controller", default="max_pressure", help="greenwave base controller")
    ap.add_argument("--seed", type=int, default=2000, help="a tuning seed: an illustration")
    ap.add_argument("--depart", type=int, default=1800,
                    help="seconds after the warm-up at which the ambulance starts")  # fmt: skip
    ap.add_argument("--out", type=Path, default=None, help="output folder (default: dashboard)")
    args = ap.parse_args(argv)
    refuse_held_out(ap, args.seed)
    if args.out:
        global OUT_DIR
        OUT_DIR = args.out
    greenwave(args.fixture, args.controller, args.seed, args.depart)


if __name__ == "__main__":
    main()
