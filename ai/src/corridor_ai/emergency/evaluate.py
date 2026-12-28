"""TASK-302 acceptance: emergency-vehicle (EV) corridor transit with vs without preemption.

    python -m corridor_ai.emergency.evaluate --config ai/configs/emergency.yaml \
        --fixture toy_corridor --controllers fixed_time \
        --policy ippo_s0=<ckpt> ippo_s1=<ckpt> ippo_s2=<ckpt> dqn_s0=<ckpt> \
        --group ippo=ippo_s0,ippo_s1,ippo_s2 --seeds 1000 1001 ... --scales 1.0 1.5

Drivers-yield variant (issue #5): add ``ai/configs/emergency_yield.yaml`` after
emergency.yaml in ``--config``. ``--set key=value`` overrides any config value.

For every (controller, scale, seed), two paired runs:
* **baseline** (ASSUMPTION, approved): same scenario, same seed, same EV
  insertion times, **no preemption**;
* **preemption**: the PreemptionManager overrides the base controller.

Reported per controller and scale:
* EV corridor transit time (tripinfo duration of EVs on the KPI corridor route)
  as median and mean. Improvement = 1 - median(pre) / median(base). Acceptance
  is >= 50 %. Also a paired Wilcoxon test on the per-seed mean EV transit;
* recovery time after each release vs the matched baseline run
  (emergency/recovery.py), with the share within ``recovery_bound_s``;
* safety: monitor violations and drift in **all** runs (must be 0);
* side effects: non-EV mean travel and waiting time, with vs without preemption;
* gridlock: a run counts as gridlocked if not every EV reached the end of its
  route by the end of the horizon. "Induced" = gridlocked with preemption while
  the matched baseline run is not.

Base controllers: ``fixed_time``, ``webster`` (flows calibrated on seed + offset
without EVs, as in marl/evaluate.py) and trained policies (``--policy LABEL=PATH``,
IPPO or DQN read from the checkpoint; ``--checkpoint`` = label ``ppo``).
``--group LABEL=a,b,c`` adds a row that pools the EV trips, recoveries and
gridlock counts of the member policies (e.g. the three IPPO training seeds).

Green-wave lights: by default the lights the base controller drives
(``env.control_mode``). ``--set emergency.preempt_lights=corridor`` lets the green
wave pre-clear every light on the route while the base controller keeps its six.

Outputs (ai/runs/emergency/<fixture>/<name>/): summary.md, ev_trips.csv,
recoveries.csv, runs.csv, and for the first seed of each controller the
schema-valid logs: system_log_events.jsonl, emergency_requests.jsonl and
signal_commands.jsonl.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import stats as sstats

from corridor_ai.common.config import ExperimentConfig, load_experiment_config
from corridor_ai.common.paths import RUNS_DIR
from corridor_ai.common.registry import Fixture, controlled_lights, load_fixture
from corridor_ai.control.command_sink import SignalCommandRecorder
from corridor_ai.control.fixed_time import fixed_time_controller
from corridor_ai.control.webster import WebsterParams, measure_lane_flows, webster_controller
from corridor_ai.emergency.preemption import PreemptionManager
from corridor_ai.emergency.recovery import QueueRecorder, recoveries
from corridor_ai.emergency.scenario import write_ev_routes
from corridor_ai.sim.core import CorridorSim
from corridor_ai.sim.metrics import parse_tripinfo, tripinfo_records

PLAN_CONTROLLERS = ("fixed_time", "webster")


def _collect(sim_metrics, sim, manager, recorder, cfg, controller, preempt, seed, scale):
    ev = tripinfo_records(sim.tripinfo_path, cfg.emergency.ev_vtypes) if sim.tripinfo_path else []
    non_ev = parse_tripinfo(sim.tripinfo_path, cfg.sim.warmup_s, cfg.emergency.ev_vtypes)
    times, series = recorder.arrays()
    return {
        "controller": controller, "preempt": preempt, "seed": seed, "scale": scale,
        "ev": ev, "non_ev": non_ev, "times": times, "series": series,
        "activations": list(manager.activations), "releases": list(manager.releases),
        "events": list(manager.events), "requests": list(manager.request_messages),
        "safety_violations": sim_metrics["safety_violations"],
        "violations_by_rule": sim.monitor.counts_by_rule(),
        "drift_mismatches": sim_metrics["drift_mismatches"],
        "reservices": sum(r.get("reservices", 0) for r in manager.releases),
        "spillback_blocks": manager.spillback_blocks,
    }  # fmt: skip


def gridlocked(run: dict) -> bool:
    """Not every EV reached the end of its route within the horizon."""
    return any(not e["arrived"] for e in run["ev"]) or len(run["ev"]) == 0


def _recorder(manager, cfg) -> QueueRecorder:
    """Queue series of every light the green wave may pre-clear (releases are looked up there)."""
    lights = {name: tls for tls, name in manager.agent_by_tls.items()}
    return QueueRecorder(lights, start_s=cfg.sim.warmup_s)


@lru_cache(maxsize=4)
def _webster_flows(fixture_name: str, cfg: ExperimentConfig, seed: int, scale: float) -> dict:
    """Calibration flows (seed + offset, no EVs), shared by the baseline and preemption run."""
    offset = WebsterParams.from_config().calibration_seed_offset
    return measure_lane_flows(load_fixture(fixture_name), cfg, seed + offset, scale)


def run_plan(fixture, cfg, controller, seed, scale, preempt, out_dir, command_log=None) -> dict:
    """fixed_time or webster as base controller. Webster drives the controlled lights
    (``env.control_mode``); the other lights, and the warm-up, run the fixed-time plan."""
    if controller not in PLAN_CONTROLLERS:
        raise ValueError(f"unknown plan controller '{controller}'")
    # calibrate before starting the evaluation run (libsumo allows one simulation at a time)
    flows = _webster_flows(fixture.name, cfg, seed, scale) if controller == "webster" else None
    end_s = cfg.sim.warmup_s + cfg.sim.horizon_s
    ev_file = write_ev_routes(fixture, cfg, seed, end_s)
    sim = CorridorSim(fixture, cfg, seed, output_dir=out_dir, scale=scale,
                      extra_route_files=[ev_file])  # fmt: skip
    sim.start()
    manager = PreemptionManager(fixture, cfg, enabled=preempt)
    recorder = _recorder(manager, cfg)
    sim.second_hooks += [manager.update, recorder]
    if command_log is not None:
        mode = "fixed_time" if controller == "fixed_time" else "adaptive"  # contract modes
        sim.second_hooks.append(
            SignalCommandRecorder(fixture.agents, controller, mode, path=command_log,
                                  mode_override=manager.command_mode)  # fmt: skip
        )
    fixed = fixed_time_controller(sim.models, cfg.limits)
    bases = [fixed]
    if flows is not None:  # fixed-time must not touch Webster's lights: it would cut their greens
        lights = list(controlled_lights(fixture, cfg.env.control_mode).values())
        background = [t for t in sim.models if t not in set(lights)]
        bases = [
            webster_controller(sim.models, flows, cfg.limits, tls_ids=lights)[0],
            fixed_time_controller(sim.models, cfg.limits, background),
        ]
    try:
        while not sim.done:
            requests: dict[str, int | None] = {}
            for base in bases if sim.time_s >= cfg.sim.warmup_s else [fixed]:
                requests.update(base.act(sim))
            if preempt:
                requests.update(manager.requests(sim))
            sim.step_second(requests)
    finally:
        metrics = sim.close(min_depart_s=cfg.sim.warmup_s)
    return _collect(metrics, sim, manager, recorder, cfg, controller, preempt, seed, scale)


def run_fixed_time(fixture, cfg, seed, scale, preempt, out_dir, command_log=None) -> dict:
    return run_plan(fixture, cfg, "fixed_time", seed, scale, preempt, out_dir, command_log)


def run_policy(fixture, cfg, checkpoint, seed, scale, preempt, out_dir, command_log=None,
               label="ppo") -> dict:  # fmt: skip
    """Greedy trained policy (IPPO or DQN, read from the checkpoint) as base controller."""
    from corridor_ai.marl.agents.dqn import DQNAgent
    from corridor_ai.marl.agents.ppo import PPOAgent
    from corridor_ai.marl.env import CorridorParallelEnv
    from corridor_ai.marl.evaluate import checkpoint_algo

    env = CorridorParallelEnv(fixture, cfg, output_dir=out_dir, command_log=command_log,
                              ev_scenario=True, preempt=preempt)  # fmt: skip
    if checkpoint_algo(checkpoint) == "dqn":
        agent, _ = DQNAgent.load(checkpoint, cfg.dqn)
        dim = agent.q.obs_dim

        def act(o, m):
            return agent.act(o, m)

    else:
        agent, _ = PPOAgent.load(checkpoint, cfg.ppo)
        dim = agent.net.obs_dim

        def act(o, m):
            return agent.act(o, m, deterministic=True)[0]

    if dim != env.obs_dim:
        raise ValueError(f"checkpoint obs_dim {dim} != env obs_dim {env.obs_dim}")
    obs, infos = env.reset(seed=seed, options={"scale": scale})
    recorder = _recorder(env.manager, cfg)
    env.sim.second_hooks.append(recorder)
    sim, manager = env.sim, env.manager
    names = list(env.agents)
    while env.agents:
        o = np.stack([obs[a] for a in names])
        m = np.stack([infos[a]["action_mask"] for a in names])
        acts = act(o, m)
        obs, _, _, _, infos = env.step({a: int(acts[i]) for i, a in enumerate(names)})
    return _collect(env.last_episode_metrics, sim, manager, recorder, cfg, label, preempt, seed,
                    scale)  # fmt: skip


def run_ppo(fixture, cfg, checkpoint, seed, scale, preempt, out_dir, command_log=None) -> dict:
    return run_policy(fixture, cfg, checkpoint, seed, scale, preempt, out_dir, command_log)


# ----------------------------------------------------------------- summarise
def _pct(base: float, new: float) -> float:
    return 100.0 * (1.0 - new / base) if base else float("nan")


def summarise(
    runs: list[dict], fixture: Fixture, cfg: ExperimentConfig, out: Path,
    groups: dict[str, list[str]] | None = None,
) -> str:  # fmt: skip
    em = cfg.emergency
    ev_rows, rec_rows, run_rows = [], [], []
    pooled = []
    for label, members in (groups or {}).items():
        for r in runs:
            if r["controller"] in members:
                # same scenario seed, different member policy: keep the pairs apart
                pooled.append(r | {"controller": label, "seed": (r["controller"], r["seed"]),
                                   "pooled": True})  # fmt: skip
    behaviour = (
        f"EVs carry SUMO's bluelight device (other drivers yield, reaction distance "
        f"{em.bluelight_reaction_dist_m:g} m; sim args {' '.join(cfg.sim.extra_args) or '-'})"
        if em.yielding
        else "EVs obey signals, other drivers do not yield"
    )
    guard = (f"on (jam ≥ {em.spillback_jam_frac:g} × storage, cross-street hold "
             f"{em.spillback_hold_s} s)" if em.spillback_guard else "off")  # fmt: skip
    lines = [
        f"# TASK-302 emergency green corridor: {fixture.name}",
        "",
        f"> **{fixture.disclaimer}**",
        "",
        f"KPI route `{fixture.kpi_route}` ({len(fixture.corridor_edges)} edges). "
        f"{em.ev_count} EVs per run (speedFactor {em.ev_speed_factor}; {behaviour}), "
        f"horizon {cfg.sim.horizon_s} s after a {cfg.sim.warmup_s} s warm-up. "
        f"Baseline = same scenario, same seeds, same EV insertion times, no preemption "
        "(ASSUMPTION). Look-ahead: current + next "
        f"{em.lookahead} intersections; green-wave lights: {em.preempt_lights} (control mode "
        f"{cfg.env.control_mode}); hold budget {em.max_hold_s} s; spillback guard "
        f"{guard}. Improvement = 1 − median(pre)/median(base). Pooled rows (groups) pool "
        "all member policies' EVs and runs.",
        "",
        "| Controller | Scale | Seeds | EVs | EV transit base: median / mean (s) | "
        "EV transit preempt: median / mean (s) | Improvement (median) | Improvement (mean) | "
        "Wilcoxon p | ≥ 50 %? | Recovery median / p90 / max (s) | Recovered ≤ "
        f"{em.recovery_bound_s} s | Censored | Non-EV travel Δ | Non-EV waiting Δ | "
        "Gridlocked runs base / preempt (induced) | Safety violations | Drift |",
        "|" + "---|" * 18,
    ]
    order = list(dict.fromkeys(r["controller"] for r in runs + pooled))
    keys = sorted(
        {(r["controller"], r["scale"]) for r in runs + pooled},
        key=lambda k: (k[0] != "fixed_time", order.index(k[0]), k[1]),
    )
    for controller, scale in keys:
        sub = [r for r in runs + pooled if r["controller"] == controller and r["scale"] == scale]
        is_pooled = any(r.get("pooled") for r in sub)
        seeds = sorted({r["seed"] for r in sub}, key=str)
        gl_b = gl_p = induced = 0
        base_ev, pre_ev, per_seed = [], [], []
        recs, nonev_b, nonev_p = [], [], []
        viol = sum(r["safety_violations"] for r in sub)
        drift = sum(r["drift_mismatches"] for r in sub)
        for seed in seeds:
            b = next(r for r in sub if r["seed"] == seed and not r["preempt"])
            p = next(r for r in sub if r["seed"] == seed and r["preempt"])
            gl_b += gridlocked(b)
            gl_p += gridlocked(p)
            induced += gridlocked(p) and not gridlocked(b)
            bt = [e["duration_s"] for e in b["ev"]]
            pt = [e["duration_s"] for e in p["ev"]]
            base_ev += bt
            pre_ev += pt
            if bt and pt:
                per_seed.append((np.mean(bt), np.mean(pt)))
            for which, r in (("base", b), ("preempt", p)):
                if is_pooled:
                    break
                for e in r["ev"]:
                    ev_rows.append({"controller": controller, "scale": scale, "seed": seed,
                                    "run": which, **e})  # fmt: skip
            for rr in recoveries(p["times"], p["series"], b["series"], p["releases"],
                                 p["activations"], em):  # fmt: skip
                recs.append(rr)
                if not is_pooled:
                    rec_rows.append({"controller": controller, "scale": scale, "seed": seed, **rr})
            nonev_b.append(b["non_ev"])
            nonev_p.append(p["non_ev"])
            for r in () if is_pooled else (b, p):
                run_rows.append({
                    "controller": controller, "scale": scale, "seed": seed, "preempt": r["preempt"],
                    "evs": len(r["ev"]), "evs_arrived": int(sum(e["arrived"] for e in r["ev"])),
                    "ev_transit_mean_s": (
                        round(float(np.mean([e["duration_s"] for e in r["ev"]])), 1)
                        if r["ev"] else None
                    ),
                    "preemptions": len(r["activations"]), "reservices": r["reservices"],
                    "spillback_blocks": r.get("spillback_blocks", 0),
                    "release_reasons": ";".join(sorted({x["reason"] for x in r["releases"]})),
                    "gridlocked": gridlocked(r),
                    "non_ev_travel_s": round(r["non_ev"]["mean_travel_time_s"], 1),
                    "non_ev_waiting_s": round(r["non_ev"]["mean_waiting_time_s"], 1),
                    "safety_violations": r["safety_violations"], "drift": r["drift_mismatches"],
                })  # fmt: skip
        med_b, med_p = float(np.median(base_ev)), float(np.median(pre_ev))
        mean_b, mean_p = float(np.mean(base_ev)), float(np.mean(pre_ev))
        imp_med, imp_mean = _pct(med_b, med_p), _pct(mean_b, mean_p)
        try:
            pval = sstats.wilcoxon([a for a, _ in per_seed], [b for _, b in per_seed]).pvalue
        except ValueError:
            pval = float("nan")
        done = [r["recovery_s"] for r in recs if r["recovery_s"] is not None]
        within = sum(1 for x in done if x <= em.recovery_bound_s)
        rec_txt = (f"{np.median(done):.0f} / {np.percentile(done, 90):.0f} / {max(done):.0f}"
                   if done else "n/a")  # fmt: skip
        nb = np.mean([x["mean_travel_time_s"] for x in nonev_b])
        np_ = np.mean([x["mean_travel_time_s"] for x in nonev_p])
        wb = np.mean([x["mean_waiting_time_s"] for x in nonev_b])
        wp = np.mean([x["mean_waiting_time_s"] for x in nonev_p])
        lines.append(
            f"| {controller} | {scale:g} | {len(seeds)} | {len(base_ev)} / {len(pre_ev)} | "
            f"{med_b:.1f} / {mean_b:.1f} | {med_p:.1f} / {mean_p:.1f} | **{imp_med:.1f} %** | "
            f"{imp_mean:.1f} % | {pval:.4f} | {'**yes**' if imp_med >= 50 else '**no**'} | "
            f"{rec_txt} | {within}/{len(recs)} ({100 * within / max(len(recs), 1):.0f} %) | "
            f"{len(recs) - len(done)} | {100 * (np_ - nb) / nb:+.1f} % | "
            f"{100 * (wp - wb) / wb:+.1f} % | {gl_b} / {gl_p} ({induced}) | {int(viol)} | "
            f"{int(drift)} |"
        )
    lines += [
        "",
        "Recovery = time after a release until the intersection's queue (30 s moving average) "
        f"is at most max({100 * em.recovery_tolerance_frac:.0f} %, "
        f"{em.recovery_tolerance_abs:g} veh) above the matched no-preemption run for "
        f"{em.recovery_sustain_s} s. Censored = the next preemption at that intersection or the "
        "end of the run came first. Non-EV Δ = change of non-emergency traffic, preemption vs "
        "baseline (positive = slower). Gridlocked = not every EV arrived within the horizon; "
        "induced = gridlocked with preemption but not in the matched baseline. Safety "
        "violations and drift are summed over all runs (baseline and preemption).",
    ]
    text = "\n".join(lines) + "\n"
    (out / "summary.md").write_text(text, "utf-8")
    for name, rows in (("ev_trips.csv", ev_rows), ("recoveries.csv", rec_rows),
                       ("runs.csv", run_rows)):  # fmt: skip
        if rows:
            with open(out / name, "w", newline="", encoding="utf-8") as fh:
                fh.write(f"# {fixture.disclaimer}\n")
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
    return text


def merge_shards(shard_dirs: list[Path], fixture: Fixture, cfg: ExperimentConfig,
                 out: Path) -> str:  # fmt: skip
    """One summary from several shard outputs (same fixture and config, disjoint runs)."""
    import pickle

    runs, groups, seen = [], {}, set()
    for d in shard_dirs:
        with open(Path(d) / "runs.pkl", "rb") as fh:
            data = pickle.load(fh)  # noqa: S301 - our own output files
        for r in data["runs"]:
            key = (r["controller"], r["scale"], r["seed"], r["preempt"])
            if key in seen:
                raise ValueError(f"duplicate run {key} in {d}")
            seen.add(key)
            runs.append(r)
        groups |= data["groups"]
    out.mkdir(parents=True, exist_ok=True)
    text = summarise(runs, fixture, cfg, out, groups)
    (out / "shards.txt").write_text("\n".join(str(d) for d in shard_dirs) + "\n", "utf-8")
    print(text)
    return text


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--config", nargs="+", default=["ai/configs/emergency.yaml"])
    p.add_argument("--fixture", default="toy_corridor")
    p.add_argument("--controllers", nargs="*", default=["fixed_time"])
    p.add_argument("--checkpoint", type=Path, help="IPPO checkpoint evaluated as label 'ppo'")
    p.add_argument("--policy", nargs="*", default=[], metavar="LABEL=PATH")
    p.add_argument("--group", nargs="*", default=[], metavar="LABEL=a,b,c")
    p.add_argument("--seeds", nargs="+", type=int, default=list(range(1000, 1010)))
    p.add_argument("--scales", nargs="+", type=float, default=[1.0])
    p.add_argument("--name", default=datetime.now().strftime("%Y%m%d-%H%M%S"))
    p.add_argument(
        "--merge",
        nargs="+",
        type=Path,
        metavar="SHARD_DIR",
        help="merge the runs.pkl of finished shards into --name (no simulation)",
    )
    p.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE",
                   help="dotted overrides, e.g. emergency.spillback_guard=false")  # fmt: skip
    args = p.parse_args(argv)
    from corridor_ai.marl.train import _parse_overrides

    overrides = {"fixture": args.fixture, **_parse_overrides(args.set)}
    cfg = load_experiment_config(*args.config, overrides=overrides)
    policies = {k: Path(v) for k, _, v in (x.partition("=") for x in args.policy)}
    if args.checkpoint is not None:
        policies.setdefault("ppo", args.checkpoint)
    groups = {k: v.split(",") for k, _, v in (x.partition("=") for x in args.group)}
    controllers = [c for c in args.controllers if c not in policies] + list(policies)
    if args.merge:
        merge_shards(args.merge, load_fixture(args.fixture), cfg,
                     RUNS_DIR / "emergency" / args.fixture / args.name)  # fmt: skip
        return
    fixture = load_fixture(args.fixture)
    out = RUNS_DIR / "emergency" / fixture.name / args.name
    out.mkdir(parents=True, exist_ok=True)
    runs = []
    for controller in controllers:
        for scale in args.scales:
            for i, seed in enumerate(args.seeds):
                for preempt in (False, True):
                    tag = f"{controller}_scale{scale:g}_seed{seed}_{'pre' if preempt else 'base'}"
                    logs = out / "logs" / tag if (i == 0 and preempt) else None
                    cmd = logs / "signal_commands.jsonl" if logs else None
                    sumo_out = out / "sumo" / tag
                    if controller in PLAN_CONTROLLERS and controller not in policies:
                        r = run_plan(fixture, cfg, controller, seed, scale, preempt, sumo_out,
                                     cmd)  # fmt: skip
                    elif controller in policies:
                        r = run_policy(fixture, cfg, policies[controller], seed, scale, preempt,
                                       sumo_out, cmd, label=controller)  # fmt: skip
                    else:
                        raise ValueError(f"unknown controller '{controller}' (use --policy)")
                    if logs:
                        logs.mkdir(parents=True, exist_ok=True)
                        outputs = {"system_log_events.jsonl": r["events"],
                                   "emergency_requests.jsonl": r["requests"]}  # fmt: skip
                        for fname, items in outputs.items():
                            (logs / fname).write_text(
                                "".join(json.dumps(x) + "\n" for x in items), "utf-8"
                            )
                    evs = [e["duration_s"] for e in r["ev"]]
                    print(f"{tag:<40} EVs {len(evs):2d} mean transit "
                          f"{np.mean(evs) if evs else float('nan'):6.1f} s  preemptions "
                          f"{len(r['activations']):3d}  viol {int(r['safety_violations'])}  "
                          f"drift {int(r['drift_mismatches'])}  gridlock {int(gridlocked(r))}",
                          flush=True)  # fmt: skip
                    runs.append(r)
    import pickle

    # raw runs, so shards can be merged into one summary (merge_shards)
    with open(out / "runs.pkl", "wb") as fh:
        pickle.dump({"runs": runs, "groups": groups}, fh)
    print(summarise(runs, fixture, cfg, out, groups))
    print(f"results: {out}")


if __name__ == "__main__":
    main()
