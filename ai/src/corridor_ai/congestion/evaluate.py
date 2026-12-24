"""Paired evaluation of the strategy portfolio on the congested twin.

    python -m corridor_ai.congestion.evaluate --scenarios pm_peak_100 am_peak_100 \
        --strategies b0 b1 s1_acyclic+guard --seeds 2000 2001 --jobs 12 --out ai/runs/congestion/dev

One JSON line per run in <out>/runs.jsonl; finished runs are skipped, so an interrupted
evaluation continues where it stopped. Every strategy gets the same demand, the same seed and
the same warm-up under b0. Test seeds need --final, after the plan is registered.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import shutil
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import yaml

from corridor_ai.common.config import ExperimentConfig, load_experiment_config
from corridor_ai.common.paths import AI_DIR, CONFIG_DIR, resolve
from corridor_ai.common.registry import active_twin, load_fixture
from corridor_ai.congestion import greenwave as GW
from corridor_ai.congestion import kpi as K
from corridor_ai.congestion.faults import LinkLoss, SensorFaults, with_faults
from corridor_ai.congestion.strategies import (
    NEEDS_PLANS,
    StrategySpec,
    build_controllers,
    optimised_plans,
    route_flows,
)
from corridor_ai.control.fixed_time import fixed_time_controller
from corridor_ai.control.topology import load_topology
from corridor_ai.control.webster import OnlineWebster
from corridor_ai.emergency.preemption import PreemptionManager
from corridor_ai.sim.core import CorridorSim
from corridor_ai.sim.metrics import parse_tripinfo

TEST_SEEDS = range(1000, 1012)  # results v2.0
HELD_OUT = (*TEST_SEEDS, *range(1100, 1112))  # and of v3.0: `test_seeds` of its portfolio


@lru_cache(maxsize=4)
def _portfolio(twin: str) -> dict[str, Any]:
    base = yaml.safe_load((CONFIG_DIR / "strategies.yaml").read_text("utf-8"))
    own = CONFIG_DIR / f"strategies_{twin}.yaml"  # replaces whole top-level sections
    return base | (yaml.safe_load(own.read_text("utf-8")) if own.exists() else {})


def portfolio() -> dict[str, Any]:
    """configs/strategies.yaml with the sections that the active twin overrides."""
    return _portfolio(active_twin())


def experiment(scenario: str, seed: int) -> ExperimentConfig:
    sim = {f"sim.{k}": v for k, v in portfolio()["sim"].items()}
    return load_experiment_config(
        overrides={"fixture": f"{active_twin()}_{scenario}", "seed": seed, **sim}
    )


@lru_cache(maxsize=2)
def sumo_net(path: str):
    import sumolib

    return sumolib.net.readNet(path, withPrograms=True)


def with_measure(fixture, scenario: str, name: str):
    """The fixture with a street measure (S6), built by `python -m corridor_twin measures`."""
    path = resolve(
        f"../simulation/.cache/build_{active_twin().removeprefix('izmir_twin_')}/measures/measures.json",
        AI_DIR,
    )
    m = json.loads(path.read_text("utf-8"))[name]
    demand = {**fixture.demand, "path": m["routes"][scenario]}
    return dataclasses.replace(fixture, net=Path(m["net"]), demand=demand)


def scenario_meta(scenario: str) -> dict[str, Any]:
    p = resolve(f"../simulation/scenarios/{active_twin()}/{scenario}/scenario.yaml", AI_DIR)
    return yaml.safe_load(p.read_text("utf-8"))


def design_source(spec: dict[str, Any], scenario: str, hour: str) -> str:
    """Scenario whose traffic B1 is designed for: the 100 % scenario of the period, or the scenario
    itself if it has another traffic pattern (`design_own`) and is not a stress test."""
    return scenario if scenario in spec.get("design_own", ()) else spec["design_scenario"][hour]


def b1_plans(scenario: str, models, limits, cycle_s: int | None = None, measure: str | None = None):
    """Plans for the period of a scenario, designed on the period's 100 % demand. With a street
    measure they are designed for the rebuilt streets and the traffic that follows from them."""
    spec = portfolio()["b1"]
    hour = scenario_meta(scenario)["hour"]
    source = design_source(spec, scenario, hour)
    design = scenario_meta(source)
    begin, end = design["warmup_s"], design["warmup_s"] + design["measure_s"]
    fx = load_fixture(f"{active_twin()}_{source}")
    if measure:
        fx = with_measure(fx, source, measure)
    flows = route_flows(Path(fx.demand["path"]), begin, end)
    cycle = cycle_s or int(spec["cycle_s"][hour])
    return optimised_plans(
        sumo_net(str(fx.net)), flows, models, limits, cycle, spec.get("own_cycle_above")
    )


def named_routes(net, fixture) -> dict[str, list[str]]:
    out = {}
    for name, r in portfolio()["routes"].items():
        if "corridor" in r:
            out[name] = list(fixture.corridor_routes[r["corridor"]])
            continue
        path, _ = net.getFastestPath(net.getEdge(r["from"]), net.getEdge(r["to"]),
                                     vClass="passenger")  # fmt: skip
        if not path:
            raise RuntimeError(f"route {name}: no path")
        out[name] = [e.getID() for e in path]
    return out


def approaches(net, topology, tls: str) -> dict[str, list[str]]:
    """Approach (its edge at the stop line) -> edges of the approach zone, nearest first."""
    out: dict[str, list[str]] = {}
    for mv in topology.lights[tls].movements:
        edges = [ln.rsplit("_", 1)[0] for ln in topology.approach[mv.in_lane]]
        cur = out.setdefault(edges[0], [])
        cur += [e for e in edges if e not in cur]
    return out


def run_one(scenario: str, strategy: str, seed: int, out: Path, scale: float = 1.0,
            params: dict[str, Any] | None = None) -> dict[str, Any]:  # fmt: skip
    t0 = time.time()
    spec = StrategySpec.parse(strategy)
    cfg = experiment(scenario, seed)
    fixture = load_fixture(cfg.fixture)
    if measure := (params or {}).get("measure"):
        fixture = with_measure(fixture, scenario, measure)
    net = sumo_net(str(fixture.net))
    topo = load_topology(str(fixture.net))
    tag = (params or {}).get("tag", "")
    work = out / "work" / "_".join(filter(None, [scenario, strategy, tag, f"{scale:g}", str(seed)]))
    if work.exists():  # left over from an interrupted run
        shutil.rmtree(work)
    work.mkdir(parents=True)  # fails if another run writes here: results must never mix
    ed = work / "edge.xml"
    extra = [Path(p) for p in fixture.demand.get("extra_files", [])]
    wave = (params or {}).get("green_wave")
    if wave is not None:
        cfg = GW.configure(cfg, wave)
        ev_fixture = GW.on_route(fixture, net, wave)
        extra.append(GW.ev_routes(ev_fixture, cfg, seed))
    sim = CorridorSim(
        fixture, cfg, seed, output_dir=work, scale=scale, extra_route_files=extra,
        additional_files=[K.edgedata_additional(work / "add.xml", ed)],
    )  # fmt: skip
    merged = {**portfolio(), "seed": seed, **(params or {})}
    plans = None
    if spec.base in NEEDS_PLANS:
        plans = b1_plans(
            scenario, sim.models, cfg.limits, (params or {}).get("b1_cycle_s"), measure
        )
    policy = None
    if spec.base in (merged.get("policies") or {}):
        from corridor_ai.congestion.policy import load_policy

        policy = load_policy(merged["policies"][spec.base], fixture, cfg, seed)
    seen = topo
    if sensors := (params or {}).get("sensors"):
        seen = with_faults(topo, SensorFaults(seed=seed, **sensors))
    ctrls = build_controllers(spec, fixture, cfg, sim.models, seen, merged, plans, policy)
    if loss := (params or {}).get("link_loss"):
        local = OnlineWebster(sim.models, cfg.limits, list(sim.models))
        sim.second_hooks.append(local.count)
        ctrls = [LinkLoss(ctrls, local, **loss)]
    if wave is not None:
        manager = PreemptionManager(ev_fixture, cfg, enabled=bool(wave.get("preempt")))
        sim.second_hooks.append(manager.update)
        if wave.get("preempt"):
            ctrls = [GW.GreenWave(ctrls, manager)]
    warm = cfg.sim.warmup_s
    collector = K.KpiCollector(topo, warm)
    sim.second_hooks.append(collector)
    sim.start()
    sim.run_controllers([fixed_time_controller(sim.models, cfg.limits)], warm)
    for c in ctrls:
        c.reset(sim)
    before = {t: m.switches for t, m in sim.machines.items()}
    sim.run_controllers(ctrls, cfg.sim.horizon_s)
    switches = {t: m.switches - before[t] for t, m in sim.machines.items() if m.n_phases > 1}
    tripinfo = sim.tripinfo_path
    base = sim.close()
    row = summarise(scenario, net, topo, fixture, collector, ed, tripinfo, base, cfg)
    # changes of green per light and hour; each costs 4 s of yellow and all-red
    row["switches_per_h"] = sum(switches.values()) / len(switches) / (cfg.sim.horizon_s / 3600)
    if wave is not None:
        row["ev"] = GW.ev_result(tripinfo, cfg, manager)
    if not (params or {}).get("keep_output"):
        for f in (ed, tripinfo, work / "add.xml"):
            f.unlink(missing_ok=True)
        work.rmdir()
    return {"scenario": scenario, "strategy": str(spec), "seed": seed, "scale": scale, **row,
            "wall_s": round(time.time() - t0, 1)}  # fmt: skip


def summarise(scenario, net, topo, fixture, col, ed, tripinfo, base, cfg) -> dict[str, Any]:
    warm = cfg.sim.warmup_s
    peak_end = warm + int(scenario_meta(scenario)["measure_s"])
    ivs = K.read_edgedata(ed, warm)
    tot = K.network_totals(ivs)
    trips = parse_tripinfo(tripinfo, min_depart_s=warm)
    hours = cfg.sim.horizon_s / 3600
    done = base["arrived_cumulative"] - (col.arrived_at_warmup or 0)
    loss_h = K.time_lost_after(tripinfo, warm, col.loss_at_warmup_s) / 3600
    wait_h = col.pending_veh_s / 3600
    peak_ivs = [iv for iv in ivs if iv[0] < peak_end]
    res: dict[str, Any] = {
        "total_delay_veh_h": loss_h + wait_h,
        "delay_in_network_veh_h": loss_h,
        "delay_edge_output_veh_h": tot["time_loss_veh_s"] / 3600,
        "delay_waiting_to_enter_veh_h": wait_h,
        "throughput_veh_h": done / hours,
        "throughput_peak_veh_h": sum(a for t, _, a, _ in col.mfd if t <= peak_end)
        / ((peak_end - warm) / 3600),
        "left_in_network": base["arrived_cumulative"] and col.mfd[-1][1],
        "never_entered": base["not_inserted"],
        "network_speed_kmh": tot["mean_speed_kmh"],
        "vehicle_km": tot["vehicle_m"] / 1000,
        "network_speed_peak_kmh": K.network_totals(peak_ivs)["mean_speed_kmh"],
        "teleports": base["teleports"],
        "safety_violations": base["safety_violations"],
        "drift_mismatches": base["drift_mismatches"],
        "spillback_events": col.spillback_events,
        "spillback_h": sum(col.spillback_s.values()) / 3600,
        "spillback_s_by_light": {k: v for k, v in sorted(col.spillback_s.items()) if v},
        "max_red_s": max(col.max_red_s.values(), default=0),
        **{k: trips[k] for k in ("co2_g_per_km", "fuel_l_per_100km", "mean_stops")},
    }
    succ = {e.getID(): [o.getID() for o in e.getOutgoing()] for e in net.getEdges()}
    rings = K.frozen_rings(ivs, succ)
    res["deadlock_intervals"] = len(rings)
    res["deadlocks"] = rings[:5]
    free = {e: net.getEdge(e).getLength() / net.getEdge(e).getSpeed() for e in succ}
    res["routes"] = {}
    for name, edges in named_routes(net, fixture).items():
        t = K.walk_route(ivs, edges, free)
        res["routes"][name] = {"mean_s": sum(t) / len(t) if t else None,
                               "p90_s": K.percentile(t, 0.9) if t else None,
                               "probes": len(t), "free_s": sum(free[e] for e in edges)}  # fmt: skip
    res["pilots"] = {}
    side = []
    for tls in topo.lights:
        ap = K.approach_delay(peak_ivs, approaches(net, topo, tls))
        for e, v in ap.items():
            kind = net.getEdge(e).getType().removeprefix("highway.").split("_")[0]
            if kind not in ("trunk", "primary", "secondary") and v["vehicles"] >= 10:
                side.append(v["delay_s"])
        if tls not in fixture.agents.values():
            continue
        n = sum(v["vehicles"] for v in ap.values())
        d = sum(v["delay_s"] * v["vehicles"] for v in ap.values() if v["vehicles"]) / max(n, 1)
        lanes = {m.in_lane for m in topo.lights[tls].movements}
        res["pilots"][tls] = {
            "delay_s": d, "los": K.los(d), "vehicles": n,
            "max_queue_veh": max((col.max_queue[ln] for ln in lanes), default=0),
            "spillback_s": col.spillback_s.get(tls, 0),
            "approaches": {e: {**v, "los": K.los(v["delay_s"]),
                               "street": net.getEdge(e).getName()} for e, v in ap.items()},
        }  # fmt: skip
    res["side_street_delay_p95_s"] = K.percentile(side, 0.95)
    res["bus"] = K.bus_times(tripinfo, warm)
    res["mfd"] = col.mfd
    return res


def _job(args: tuple) -> dict[str, Any]:
    scenario, strategy, seed, scale, out, params = args
    try:
        return run_one(scenario, strategy, seed, Path(out), scale, params)
    except Exception as exc:  # reported per run; the batch goes on
        return {"scenario": scenario, "strategy": strategy, "seed": seed, "scale": scale,
                "error": f"{type(exc).__name__}: {exc}"}  # fmt: skip


def run_key(r: dict[str, Any]) -> tuple:
    return (r["scenario"], r["strategy"], r["seed"], r["scale"], r.get("tag", ""))


def run_batch(jobs: list[tuple], out: Path, workers: int) -> list[dict[str, Any]]:
    """Run jobs (scenario, strategy, seed, scale, params); one process per run (libsumo)."""
    out.mkdir(parents=True, exist_ok=True)
    log = out / "runs.jsonl"
    done = {}
    if log.exists():
        for line in log.read_text("utf-8").splitlines():
            r = json.loads(line)
            if "error" not in r:
                done[run_key(r)] = r
    todo = []
    for scenario, strategy, seed, scale, params in jobs:
        tag = (params or {}).get("tag", "")
        if (scenario, str(StrategySpec.parse(strategy)), seed, scale, tag) not in done:
            todo.append((scenario, strategy, seed, scale, str(out), params))
    print(f"{len(todo)} runs to do, {len(jobs) - len(todo)} already done", flush=True)
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn"), max_tasks_per_child=1) as ex:
        futures = {ex.submit(_job, j): j for j in todo}
        for i, f in enumerate(as_completed(futures), 1):
            r = f.result()
            tag = (futures[f][5] or {}).get("tag", "")
            if tag:
                r["tag"] = tag
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(r) + "\n")
            done[run_key(r)] = r
            what = r.get("error") or (
                f"delay {r['total_delay_veh_h']:.0f} veh-h, {r['throughput_veh_h']:.0f} veh/h, "
                f"teleports {r['teleports']:.0f}, violations {r['safety_violations']:.0f}, "
                f"{r['wall_s']:.0f} s"
            )
            print(f"[{i}/{len(todo)}] {r['scenario']} {r['strategy']}{tag and ' ' + tag} "
                  f"s{r['seed']}: {what}", flush=True)  # fmt: skip
    return list(done.values())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--scenarios", nargs="+", required=True)
    ap.add_argument("--strategies", nargs="+", required=True)
    ap.add_argument("--seeds", nargs="+", type=int, required=True)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--jobs", type=int, default=max((os.cpu_count() or 2) - 2, 1))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--final", action="store_true", help="allow the held-out test seeds")
    args = ap.parse_args(argv)
    if not args.final and set(args.seeds) & set(HELD_OUT):
        ap.error(
            "seeds 1000-1011 and 1100-1111 are held out; use --final for the registered evaluation"
        )
    jobs = [(sc, st, s, args.scale, None)
            for s in args.seeds for sc in args.scenarios for st in args.strategies]  # fmt: skip
    rows = run_batch(jobs, args.out.resolve(), args.jobs)
    return 1 if any("error" in r for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
