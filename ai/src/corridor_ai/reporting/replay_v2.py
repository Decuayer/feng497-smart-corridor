"""Before/after recordings of izmir_twin_v2 for the dashboard (SIMULATION output, gitignored).

    python -m corridor_ai.reporting.replay_v2 --strategies b0 s1_acyclic [--scenario pm_peak_100]

Runs each strategy with the code of the evaluation on the same traffic and seed and records, from
the moment the strategy takes over:

* every vehicle once per second, in gzipped one-minute chunks that the dashboard loads when it
  needs them: ``<scenario>/<strategy>/<minute>.bin.gz``;
* the network numbers and the level of service of every light every 5 s, as the live dashboard
  shows them (bridge/live_metrics.py).

Chunk format, little endian, per second: uint16 n, then n x uint16 id, n x uint16 x, n x uint16 y
(decimetres from the corner of the area) and n x uint8 speed (km/h). Arrays, not records: they
compress better.
"""

from __future__ import annotations

import argparse
import gzip
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from corridor_ai.common.paths import AI_DIR

OUT_DIR = AI_DIR.parent / "dashboard" / "public" / "data" / "replay"
CHUNK_S = 60
DM = 10  # positions in decimetres
SERIES = ("vehicles", "waiting_outside", "throughput_veh_h", "total_delay_veh_h", "co2_kg",
          "mean_speed_kmh", "production_veh_km_h", "spillback_lights")  # fmt: skip


def encode(frames: list[list[tuple[int, float, float, float]]]) -> bytes:
    out = []
    for rows in frames:
        a = np.array(rows, dtype=float).reshape(-1, 4)
        out.append(np.array([len(a)], "<u2").tobytes())
        out.append(a[:, 0].astype("<u2").tobytes())
        out += [np.clip(np.round(a[:, k] * DM), 0, 65535).astype("<u2").tobytes() for k in (1, 2)]
        out.append(np.clip(np.round(a[:, 3] * 3.6), 0, 255).astype("u1").tobytes())
    return gzip.compress(b"".join(out), 6, mtime=0)


def area(net, edges: list[str], margin_m: float = 200.0) -> list[float]:
    pts = [p for e in edges for p in net.getEdge(e).getShape()]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [min(xs) - margin_m, min(ys) - margin_m, max(xs) + margin_m, max(ys) + margin_m]


def warmed_up(scenario: str, strategy: str, seed: int, params: dict | None = None,
              extra_routes: list[Path] | None = None):  # fmt: skip
    """(sim, controllers, net, topology, fixture, portfolio) at the moment the strategy takes
    over: the same set-up as in the evaluation."""
    from corridor_ai.common.registry import load_fixture
    from corridor_ai.congestion import evaluate as E
    from corridor_ai.congestion.strategies import NEEDS_PLANS, StrategySpec, build_controllers
    from corridor_ai.control.fixed_time import fixed_time_controller
    from corridor_ai.control.topology import load_topology
    from corridor_ai.sim.core import CorridorSim

    spec, cfg = StrategySpec.parse(strategy), E.experiment(scenario, seed)
    fx = load_fixture(cfg.fixture)
    net, topo = E.sumo_net(str(fx.net)), load_topology(str(fx.net))
    merged = {**E.portfolio(), **(params or {})}
    sim = CorridorSim(fx, cfg, seed, extra_route_files=[
        *(Path(p) for p in fx.demand["extra_files"]), *(extra_routes or [])])  # fmt: skip
    policy = None
    if spec.base in (merged.get("policies") or {}):
        from corridor_ai.congestion.policy import load_policy

        policy = load_policy(merged["policies"][spec.base], fx, cfg, seed)
    plans = E.b1_plans(scenario, sim.models, cfg.limits) if spec.base in NEEDS_PLANS else None
    ctrls = build_controllers(spec, fx, cfg, sim.models, topo, merged, plans, policy)
    sim.start()
    sim.run_controllers([fixed_time_controller(sim.models, cfg.limits)], cfg.sim.warmup_s)
    for c in ctrls:
        c.reset(sim)
    return sim, ctrls, net, topo, fx, merged


def record(
    scenario: str, strategy: str, seed: int, window_s: int, out: Path, params: dict | None = None
) -> dict[str, Any]:
    from corridor_ai.bridge.live_metrics import SAMPLE_S, LiveMetrics

    sim, ctrls, net, topo, fx, merged = warmed_up(scenario, strategy, seed, params)
    live = LiveMetrics(sim, net, topo, set(fx.agents.values()), {}, {},
                       merged["mfd"]["critical_vehicles"])  # fmt: skip
    sim.second_hooks.append(live)
    x0, y0, x1, y1 = area(net, [e for r in fx.corridor_routes.values() for e in r])
    folder, api, ids = out / scenario / strategy, sim.api, {}
    folder.mkdir(parents=True, exist_ok=True)
    frames, series, los = [], {k: [] for k in SERIES}, []
    for s in range(1, window_s + 1):
        sim.run_controllers(ctrls, 1)
        rows = []
        for v in api.vehicle.getIDList():
            x, y = api.vehicle.getPosition(v)
            if x0 <= x <= x1 and y0 <= y <= y1:
                rows.append((ids.setdefault(v, len(ids)), x - x0, y - y0, api.vehicle.getSpeed(v)))
        frames.append(rows)
        if int(sim.time_s) % SAMPLE_S == 0:
            p = live.payload(sim, None)
            for k in SERIES:
                series[k].append(p["network"][k])
            los.append("".join(x["los"] or "-" for x in p["lights"]))
        if s % CHUNK_S == 0:
            (folder / f"{s // CHUNK_S - 1}.bin.gz").write_bytes(encode(frames))
            frames = []
    lights = []
    for tls in topo.lights:
        x, y = np.mean([net.getEdge(a.edge).getShape()[-1] for a in live.approaches[tls]], axis=0)
        lights.append([round(float(x - x0), 1), round(float(y - y0), 1)])
    roads = []
    for e in net.getEdges():
        shape = e.getShape()
        if any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in shape):
            roads.append([e.getLaneNumber(), *(round(v, 1) for x, y in shape
                                               for v in (x - x0, y - y0))])  # fmt: skip
    violations = sim.close()["safety_violations"]
    return {"strategy": strategy, "series": series, "los": los, "safety_violations": violations,
            "size_m": [round(x1 - x0), round(y1 - y0)], "lights": lights, "roads": roads,
            "ids": len(ids)}  # fmt: skip


def main(argv: list[str] | None = None) -> None:
    from corridor_ai.common.registry import active_twin
    from corridor_ai.congestion.evaluate import portfolio
    from corridor_ai.reporting.demo_data import refuse_held_out

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", default="pm_peak_100")
    ap.add_argument("--strategies", nargs="+", default=["b0", "s1_acyclic"])
    ap.add_argument("--seed", type=int, default=2000, help="a tuning seed: an illustration")
    ap.add_argument("--window", type=int, default=1800, help="seconds recorded")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    args = ap.parse_args(argv)
    refuse_held_out(ap, args.seed)
    if args.window % CHUNK_S:
        ap.error("--window must be whole minutes")
    with ProcessPoolExecutor(args.jobs) as ex:
        jobs = [ex.submit(record, args.scenario, s, args.seed, args.window, args.out)
                for s in args.strategies]  # fmt: skip
        runs = [j.result() for j in jobs]
    shared = {k: runs[0][k] for k in ("size_m", "lights", "roads")}
    meta = {
        "scenario": args.scenario, "seed": args.seed, "window_s": args.window,
        "chunk_s": CHUNK_S, "sample_s": 5,
        "critical_vehicles": portfolio()["mfd"]["critical_vehicles"],
        "source": f"SUMO digital twin {active_twin()} (simulation), one run per strategy, "
                  "corridor_ai.reporting.replay_v2",
        **shared,
        "runs": {r["strategy"]: {k: r[k] for k in ("series", "los", "safety_violations", "ids")}
                 for r in runs},
    }  # fmt: skip
    path = args.out / args.scenario / "meta.json.gz"
    path.write_bytes(gzip.compress(json.dumps(meta, separators=(",", ":")).encode(), mtime=0))
    index = {
        m.parent.name: list(json.loads(gzip.decompress(m.read_bytes()))["runs"])
        for m in sorted(args.out.glob("*/meta.json.gz"))
    }
    (args.out / "index.json").write_text(json.dumps(index, indent=1), "utf-8")
    size = sum(f.stat().st_size for f in path.parent.rglob("*.gz")) / 1e6
    print(f"written {path.parent} ({size:.1f} MB)")


if __name__ == "__main__":
    main()
