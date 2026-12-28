"""Real-network onboarding kit: from Öykü's network to a checked ai/ fixture.

    python -m corridor_ai.onboarding --name real_v1 \
        --net ../simulation/<path>/network.net.xml.gz \
        --tls alsancak_station=<id> lozan=<id> montro=<id> basmane=<id> cankaya=<id> \
              konak_pier=<id> \
        [--routes ../simulation/<path>/routes.rou.xml] [--kpi-direction reverse] [--write]

The six TLS ids default to ``sumo_tls_id`` in shared/contracts/intersections.yaml
once Öykü fills them in; ``--tls`` overrides. The corridor order is the
registry order (Alsancak Station -> Konak Pier) unless ``--order`` is given.

Steps (each gives PASS / WARN / FAIL in the report):

1. **Static checks** (sumolib, no simulation): the network loads, the six ids
   are distinct traffic lights, each light has >= 2 green phases, no green
   phase shows priority green on two foe links, and every incoming lane gets
   green in some phase.
2. **Corridor**: the shortest route through the six lights in order, both
   directions; its length against the 3 km KPI corridor (WARN outside
   ±25 %), and the non-agent ("background") lights on it.
3. **Fixture files** in ai/sim_fixtures/<name>/: ``corridor.yaml`` and
   ``fixture.yaml`` (the ai/configs/fixtures.yaml entry). Demand: ``--routes``
   (type ``file``) or, without routes, PLACEHOLDER random background trips
   (SUMO randomTrips.py) plus corridor through and cross traffic (``corridor_od``).
   ``--write`` also appends the entry to ai/configs/fixtures.yaml.
4. **SUMO smoke runs**: fixed-time for ``--smoke-s`` seconds and the MARL
   environment with random legal actions: 0 drift and 0 safety violations
   required; teleports and lights without traffic are WARN.
5. **Policy transfer**: whether the trained DQN/IPPO checkpoints fit the new
   observation size (directly, or by padding with ``env.k_max``), else retrain.

The report (ai/runs/onboarding/<name>/report.md) ends with the next commands.
Nothing is written outside ai/; the network itself stays in simulation/.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from corridor_ai.common.paths import (
    AI_DIR,
    CHECKPOINT_DIR,
    CONFIG_DIR,
    FIXTURE_DIR,
    REPO_ROOT,
    RUNS_DIR,
)
from corridor_ai.common.registry import load_intersections

KPI_CORRIDOR_M = 3000.0


@dataclass
class Check:
    step: str
    name: str
    status: str  # PASS | WARN | FAIL
    detail: str = ""


@dataclass
class Report:
    name: str
    checks: list[Check] = field(default_factory=list)
    info: dict[str, Any] = field(default_factory=dict)

    def add(self, step: str, name: str, ok: bool | None, detail: str = "") -> None:
        status = "PASS" if ok else ("WARN" if ok is None else "FAIL")
        self.checks.append(Check(step, name, status, detail))

    @property
    def failed(self) -> bool:
        return any(c.status == "FAIL" for c in self.checks)


def _rel(p: Path) -> str:
    """Path relative to ai/ inside the repository (as fixtures.yaml expects), else absolute."""
    p = Path(p).resolve()
    return os.path.relpath(p, AI_DIR) if p.is_relative_to(REPO_ROOT) else str(p)


def default_tls() -> dict[str, str | None]:
    return {i.id: i.sumo_tls_id for i in load_intersections()}


# ------------------------------------------------------------- 1. static
def static_checks(net_path: Path, tls: dict[str, str], rep: Report):
    import sumolib

    from corridor_ai.sim.tls_model import GREEN_CHARS, load_tls_models

    try:
        net = sumolib.net.readNet(str(net_path), withPrograms=True)
    except Exception as exc:  # noqa: BLE001 - any parse error is a FAIL
        rep.add("static", "network loads", False, f"{type(exc).__name__}: {exc}")
        return None
    size = f"{len(net.getEdges())} edges, {len(net.getTrafficLights())} traffic lights"
    rep.add("static", "network loads", True, size)
    missing = [f"{c}={t}" for c, t in tls.items() if not t]
    rep.add("static", "six TLS ids given", not missing,
            f"missing: {', '.join(missing)}" if missing else "")  # fmt: skip
    if missing:
        return None
    rep.add("static", "TLS ids distinct", len(set(tls.values())) == len(tls))
    models = load_tls_models(str(net_path))
    unknown = [f"{c}={t}" for c, t in tls.items() if t not in models]
    rep.add("static", "TLS ids exist in the network", not unknown, ", ".join(unknown))
    if unknown:
        return None
    for cid, t in tls.items():
        m = models[t]
        rep.add("static", f"{cid}: >= 2 green phases", m.n_phases >= 2,
                f"{m.n_phases} green phases, {m.n_links} links")  # fmt: skip
        bad = [(k, m.conflicting_greens(s)) for k, s in enumerate(m.green_states)]
        bad = [(k, c) for k, c in bad if c]
        rep.add("static", f"{cid}: no conflicting greens", not bad,
                "; ".join(f"phase {k}: foe links {c[:3]}" for k, c in bad))  # fmt: skip
        served = {ln for k, s in enumerate(m.green_states) for i, ch in enumerate(s)
                  if ch in GREEN_CHARS for ln in m.link_in_lanes[i]}  # fmt: skip
        starved = sorted(set(m.incoming_lanes) - served)
        rep.add("static", f"{cid}: every incoming lane gets green", not starved,
                ", ".join(starved[:5]))  # fmt: skip
    rep.info["k_auto"] = max(models[t].n_phases for t in tls.values())
    return net


# ----------------------------------------------------------- 2. corridor
def corridor_checks(net, tls: dict[str, str], order: list[str], rep: Report) -> dict:
    from corridor_ai.sim.corridor import corridor_route, lights_on_route

    names = {t: c for c, t in tls.items()}
    seq = [tls[c] for c in order]
    first, last = order[0].split("_")[0], order[-1].split("_")[0]
    routes = {}
    for rname, s in ((f"{first}_to_{last}", seq), (f"{last}_to_{first}", seq[::-1])):
        try:
            cost, edges = corridor_route(net, s)
        except RuntimeError as exc:
            rep.add("corridor", f"route {rname}", False, str(exc))
            continue
        lights = lights_on_route(net, edges)
        agents = [names[t] for t in lights if t in names]
        bg = [t for t in lights if t not in names]
        routes[rname] = {"length_m": round(cost, 1), "agents_in_order": agents,
                         "background_lights": bg, "edges": edges}  # fmt: skip
        rep.add("corridor", f"route {rname} passes the six lights in order",
                agents == [names[t] for t in s], f"{len(edges)} edges")  # fmt: skip
        dev = abs(cost - KPI_CORRIDOR_M) / KPI_CORRIDOR_M
        rep.add("corridor", f"route {rname} length ≈ 3 km", True if dev <= 0.25 else None,
                f"{cost / 1000:.2f} km")  # fmt: skip
        rep.add(
            "corridor",
            f"route {rname}: no background lights",
            True if not bg else None,
            f"{len(bg)} non-agent lights stay fixed-time: {', '.join(bg[:4])}" if bg else "",
        )
    return routes


# ------------------------------------------------------------ 3. fixture
def random_trips(net_path: Path, out: Path, end_s: int = 3600, period: float = 2.0,
                 seed: int = 42) -> Path:  # fmt: skip
    import sumo

    tool = Path(sumo.SUMO_HOME) / "tools" / "randomTrips.py"
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, SUMO_HOME=str(sumo.SUMO_HOME))
    proc = subprocess.run([sys.executable, str(tool), "-n", str(Path(net_path).resolve()),
                           "-o", str(out), "--end", str(end_s), "--period", str(period),
                           "--seed", str(seed), "--fringe-factor", "5", "--min-distance", "300",
                           "--validate"],
                          capture_output=True, text=True, cwd=out.parent, env=env)  # fmt: skip
    if proc.returncode != 0:
        raise RuntimeError(f"randomTrips.py failed: {(proc.stderr or proc.stdout)[-300:]}")
    for tmp in out.parent.glob("*.rou.*"):  # --validate side outputs
        tmp.unlink()
    return out


def write_fixture(name: str, net_path: Path, tls: dict[str, str], routes: dict,
                  kpi: str, routes_file: Path | None, out_dir: Path,
                  rep: Report) -> Path:  # fmt: skip
    out_dir.mkdir(parents=True, exist_ok=True)
    header = (
        f"# Corridor routes for fixture {name} (generated by corridor_ai.onboarding;\n"
        "# do not edit by hand). Shortest routes through the six agent lights.\n"
    )
    (out_dir / "corridor.yaml").write_text(
        header + yaml.safe_dump({"routes": routes}, sort_keys=False), "utf-8"
    )
    if routes_file is not None:
        demand: dict[str, Any] = {"type": "file", "path": _rel(routes_file)}
    else:
        trips = random_trips(net_path, out_dir / "random.trips.xml")
        names = list(routes)
        demand = {"type": "corridor_od", "background": _rel(trips),
                  "through_vph": {names[0]: 300, names[-1]: 300},
                  "cross_vph_per_approach": 100}  # fmt: skip
        rep.add("fixture", "demand", None,
                "no --routes: PLACEHOLDER random trips + corridor through/cross traffic "
                "(ASSUMPTION, uncalibrated)")  # fmt: skip
    entry = {name: {
        "description": f"Onboarded network {_rel(net_path)} (corridor_ai.onboarding).",
        "net": _rel(net_path), "demand": demand, "agents": dict(tls),
        "corridor": {"file": _rel(out_dir / "corridor.yaml"), "kpi_route": kpi},
        "placeholder": routes_file is None,
    }}  # fmt: skip
    path = out_dir / "fixture.yaml"
    path.write_text(yaml.safe_dump(entry, sort_keys=False, allow_unicode=True), "utf-8")
    rep.add("fixture", "fixture entry written", True, _rel(path))
    return path


def append_to_fixtures(entry_file: Path, fixtures_file: Path = CONFIG_DIR / "fixtures.yaml"):
    entry = yaml.safe_load(entry_file.read_text("utf-8"))
    (name,) = entry
    existing = yaml.safe_load(fixtures_file.read_text("utf-8"))
    if name in existing:
        raise ValueError(f"fixture '{name}' already exists in {fixtures_file.name}")
    text = fixtures_file.read_text("utf-8").rstrip() + "\n\n" + yaml.safe_dump(
        entry, sort_keys=False, allow_unicode=True)  # fmt: skip
    fixtures_file.write_text(text, "utf-8")


# ---------------------------------------------------------------- 4. smoke
def smoke_fixed_time(fixture, smoke_s: int, rep: Report) -> None:
    from corridor_ai.common.config import load_experiment_config
    from corridor_ai.control.fixed_time import fixed_time_controller
    from corridor_ai.sim.core import CorridorSim

    cfg = load_experiment_config(overrides={"sim.write_tripinfo": False})
    sim = CorridorSim(fixture, cfg, seed=7, end_s=smoke_s)
    seen = {t: 0 for t in fixture.agents.values()}
    sim.start()
    try:
        ctrl = fixed_time_controller(sim.models, cfg.limits)
        while not sim.done:
            sim.run_controllers([ctrl], 1)
            if int(sim.time_s) % 30 == 0:
                for t in seen:
                    seen[t] += sum(sim.api.lane.getLastStepVehicleNumber(ln)
                                   for ln in sim.models[t].incoming_lanes)  # fmt: skip
    finally:
        m = sim.close()
    rep.add("smoke", f"fixed-time {smoke_s} s: 0 drift", m["drift_mismatches"] == 0,
            f"{sim.drift_checks} checks")  # fmt: skip
    rep.add("smoke", "fixed-time: 0 safety violations", m["safety_violations"] == 0,
            str(sim.monitor.counts_by_rule()) if m["safety_violations"] else "")  # fmt: skip
    rep.add("smoke", "vehicles arrive", m["arrived_cumulative"] > 0,
            f"{m['arrived_cumulative']:.0f} arrived")  # fmt: skip
    rep.add("smoke", "teleports", True if m["teleports"] == 0 else None,
            f"{m['teleports']:.0f} teleports")  # fmt: skip
    idle = [c for c, t in fixture.agents.items() if seen[t] == 0]
    rep.add("smoke", "traffic at all six lights", True if not idle else None, ", ".join(idle))


def smoke_env(fixture, smoke_s: int, rep: Report) -> int:
    import numpy as np

    from corridor_ai.common.config import load_experiment_config
    from corridor_ai.marl.env import CorridorParallelEnv

    cfg = load_experiment_config(overrides={"sim.horizon_s": smoke_s, "sim.warmup_s": 60,
                                            "sim.write_tripinfo": False})  # fmt: skip
    env = CorridorParallelEnv(fixture, cfg)
    rng = np.random.default_rng(0)
    try:
        _, infos = env.reset(seed=11)
        while env.agents:
            acts = {a: int(rng.choice(np.flatnonzero(infos[a]["action_mask"])))
                    for a in env.agents}  # fmt: skip
            _, _, _, _, infos = env.step(acts)
        ep = env.last_episode_metrics
    finally:
        env.close()
    rep.add("smoke", "MARL env, random legal actions: 0 drift / 0 violations / 0 illegal",
            ep["drift_mismatches"] == 0 and ep["safety_violations"] == 0
            and ep["illegal_actions"] == 0, f"obs_dim {env.obs_dim}")  # fmt: skip
    return env.obs_dim


# ------------------------------------------------------- 5. policy transfer
def policy_transfer(rep: Report, n_agents: int = 6) -> list[str]:
    import torch

    k_new = rep.info.get("k_auto")
    lines = []
    for ckpt in sorted(CHECKPOINT_DIR.glob("*/*/301b_*/model_final.pt")):
        d = torch.load(ckpt, map_location="cpu", weights_only=False)
        if "obs_dim" not in d or "k_max" not in d:
            continue
        obs_dim, k_ckpt = int(d["obs_dim"]), int(d["k_max"])
        if len(d.get("agents") or []) not in (0, n_agents):
            lines.append(f"`{_rel(ckpt)}`: {len(d['agents'])} agents → retrain")
            continue
        if k_new is None:
            verdict = "unknown"
        elif k_new == k_ckpt:
            verdict = "fits directly (weights are network-specific: fine-tune or retrain)"
        elif k_new < k_ckpt:
            verdict = f"fits with --set env.k_max={k_ckpt} (fine-tune or retrain)"
        else:
            verdict = f"does not fit (new k {k_new} > {k_ckpt}): retrain"
        lines.append(f"`{_rel(ckpt)}`: obs_dim {obs_dim} → {verdict}")
    rep.add("transfer", "trained checkpoints found", True if lines else None,
            f"{len(lines)} checkpoints" if lines else "none in ai/checkpoints")  # fmt: skip
    return lines


# ------------------------------------------------------------------ report
def render(rep: Report, transfer: list[str], name: str) -> str:
    icon = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌"}
    n = {s: sum(c.status == s for c in rep.checks) for s in icon}
    lines = [f"# Onboarding report: `{name}`", "",
             f"**{'FAILED' if rep.failed else 'READY'}**: {n['PASS']} pass, {n['WARN']} warn, "
             f"{n['FAIL']} fail.", "", "| Step | Check | Result | Detail |",
             "|---|---|---|---|"]  # fmt: skip
    for c in rep.checks:
        lines.append(f"| {c.step} | {c.name} | {icon[c.status]} {c.status} | "
                     f"{c.detail.replace('|', '/')} |")  # fmt: skip
    if transfer:
        lines += ["", "**Policy transfer**", ""] + [f"- {t}" for t in transfer]
    if not rep.failed:
        lines += ["", "**Next commands**", "", "```bash",
                  f"python -m corridor_ai.onboarding --name {name} ... --write   "
                  "# if not yet written",
                  f"python -m corridor_ai.marl.evaluate --fixture {name} --controllers "
                  "fixed_time webster --seeds 1000 1001 1002 --scales 1.0",
                  f"python -m corridor_ai.marl.train --config ai/configs/marl_dqn.yaml "
                  f"--fixture {name} --seed 0",
                  f"python -m corridor_ai.emergency.evaluate --config ai/configs/emergency.yaml "
                  f"--fixture {name} --controllers fixed_time --seeds 1000 1001 1002",
                  "```"]  # fmt: skip
    return "\n".join(lines) + "\n"


def run(name: str, net_path: Path, tls: dict[str, str], order: list[str],
        routes_file: Path | None = None, kpi_direction: str = "forward", smoke_s: int = 1800,
        write: bool = False, out_dir: Path | None = None,
        fixture_dir: Path | None = None) -> tuple[Report, str]:  # fmt: skip
    from corridor_ai.common.registry import load_fixture

    rep = Report(name)
    out_dir = out_dir or RUNS_DIR / "onboarding" / name
    fixture_dir = fixture_dir or FIXTURE_DIR / name
    out_dir.mkdir(parents=True, exist_ok=True)
    net = static_checks(net_path, tls, rep)
    transfer: list[str] = []
    if net is not None and not rep.failed:
        routes = corridor_checks(net, tls, order, rep)
        if len(routes) == 2 and not rep.failed:
            kpi = list(routes)[0 if kpi_direction == "forward" else 1]
            try:
                entry = write_fixture(name, net_path, tls, routes, kpi, routes_file,
                                      fixture_dir, rep)  # fmt: skip
            except RuntimeError as exc:
                rep.add("fixture", "fixture entry written", False, str(exc))
                return rep, _finish(rep, transfer, name, out_dir)
            fixture = load_fixture(name, fixtures_file=entry)
            smoke_fixed_time(fixture, smoke_s, rep)
            if not rep.failed:
                smoke_env(fixture, min(smoke_s, 900), rep)
            transfer = policy_transfer(rep)
            if write and not rep.failed:
                append_to_fixtures(entry)
                rep.add("fixture", "appended to ai/configs/fixtures.yaml", True)
    return rep, _finish(rep, transfer, name, out_dir)


def _finish(rep: Report, transfer: list[str], name: str, out_dir: Path) -> str:
    text = render(rep, transfer, name)
    (out_dir / "report.md").write_text(text, "utf-8")
    return text


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)  # fmt: skip
    ap.add_argument("--name", required=True, help="fixture name, e.g. real_v1")
    ap.add_argument("--net", type=Path, required=True, help=".net.xml(.gz) from simulation/")
    ap.add_argument("--tls", nargs="*", default=[], metavar="ID=TLS",
                    help="contract id = SUMO TLS id (default: intersections.yaml)")  # fmt: skip
    ap.add_argument("--order", help="comma-separated corridor order (default: registry order)")
    ap.add_argument("--routes", type=Path, help="route/trip file (else PLACEHOLDER demand)")
    ap.add_argument("--kpi-direction", choices=("forward", "reverse"), default="forward")
    ap.add_argument("--smoke-s", type=int, default=1800)
    ap.add_argument("--write", action="store_true", help="append to ai/configs/fixtures.yaml")
    ap.add_argument("--fixture-dir", type=Path, help="default ai/sim_fixtures/<name>")
    args = ap.parse_args(argv)
    tls = default_tls()
    for item in args.tls:
        k, _, v = item.partition("=")
        if k not in tls:
            ap.error(f"unknown intersection id '{k}' (expected one of {sorted(tls)})")
        tls[k] = v
    order = args.order.split(",") if args.order else list(tls)
    if sorted(order) != sorted(tls):
        ap.error("--order must list each of the six intersection ids once")
    rep, text = run(args.name, args.net, tls, order, args.routes, args.kpi_direction,
                    args.smoke_s, args.write, fixture_dir=args.fixture_dir)  # fmt: skip
    print(text)
    print(f"-> {RUNS_DIR / 'onboarding' / args.name / 'report.md'}")
    sys.exit(1 if rep.failed else 0)


if __name__ == "__main__":
    main()
