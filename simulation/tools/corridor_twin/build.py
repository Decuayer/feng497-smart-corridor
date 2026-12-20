"""One-command build of izmir_twin_v1 (network, plans, demand, scenarios)."""

from __future__ import annotations

import gzip
import json
import re
import shutil
from pathlib import Path
from typing import Any

from corridor_twin import demand as D
from corridor_twin import plans as P
from corridor_twin import scenarios as S
from corridor_twin.config import TwinConfig
from corridor_twin.network import build_network, check_camera_approaches, finish_network


def scen_root(cfg: TwinConfig) -> Path:
    return cfg.scen_dir


def hour_scale(cfg: TwinConfig, hour: str) -> float:
    return float(cfg.raw["demand"]["entry_scale"][hour])


def obs_scale(cfg: TwinConfig, hour: str) -> float:
    return float(cfg.raw["demand"].get("observed_scale", {}).get(hour, 1.0))


def check_network(cfg: TwinConfig, net, net_file: Path) -> None:
    """Camera lanes, pilots, conflicts and signal limits; raises on any problem."""
    from corridor_ai.common.config import SignalLimits
    from corridor_ai.netbuild.checks import check_net
    from corridor_ai.netbuild.tls_plans import plan_issues

    gen = cfg.generated_dir
    problems = check_camera_approaches(net, cfg)
    limits = SignalLimits()
    checks = check_net(str(net_file))
    for tid, prog in P.read_programs(gen / "tllogic.tll.xml").items():
        problems += [f"{tid}: {i}" for i in plan_issues(prog, limits)]
    for cid in cfg.raw["pilot"]:
        if cid not in checks:
            problems.append(f"pilot {cid} has no traffic light")
    for t, c in checks.items():  # conflicting greens / unyielded conflicts / timing: fail
        problems += [f"{t}: {k} {v}" for k, v in (("conflicting greens", c.gg_conflicts),
                     ("unyielded", c.unyielded), ("timing", c.timing)) if v]  # fmt: skip
    if problems:
        raise RuntimeError("network checks failed:\n  " + "\n  ".join(problems))


def build(cfg: TwinConfig, log=print) -> dict[str, Any]:
    if cfg.raw["demand"].get("method") == "lp":
        from corridor_twin.build_lp import build_lp

        return build_lp(cfg, log)
    import sumolib

    gen = cfg.generated_dir
    log("1/6 network (OSM -> netconvert stages 1-3)")
    netres = build_network(cfg)
    work = cfg.work_dir
    initial = sumolib.net.readNet(str(netres.net), withPrograms=True)

    log("2/6 candidate routes")
    raw = D.candidate_routes(cfg, netres.net, work / "candidates_raw.rou.xml")
    local = set(cfg.raw["demand"]["local_classes"])
    kept = D.no_rat_runs(D.read_routes(raw), initial, local)
    cand = D.write_routes(work / "candidates.rou.xml", kept)

    log("3/6 IZUM targets and design-hour demand")
    targets = D.izum_targets(cfg)
    D.write_json(gen / "izum_targets.json", targets)
    hours: dict[str, D.HourDemand] = {}

    def hour_demand(h: str) -> D.HourDemand:
        if h not in hours:
            hours[h] = D.build_hour(
                cfg, initial, netres.net, cand, targets, h, work / f"{h}.rou.xml",
                label=f"{h} ({' - '.join(D.CLOCK[h])})", entry_scale=hour_scale(cfg, h),
                obs_scale=obs_scale(cfg, h),
            )  # fmt: skip
        return hours[h]

    design = cfg.scenarios[cfg.raw["webster"]["design_scenario"]]["hour"]
    dh = hour_demand(design)

    log("4/6 Webster plans and final network")
    report = P.webster_programs(
        initial,
        work / "initial.tll.xml",
        dh.routes_file,
        cfg.raw["webster"],
        gen / "tllogic.tll.xml",
    )
    D.write_json(gen / "webster.json", report)
    net_file = finish_network(cfg, gen / "tllogic.tll.xml")
    net = sumolib.net.readNet(str(net_file), withPrograms=True)
    check_network(cfg, net, net_file)

    log("5/6 scenarios")
    sc = cfg.raw["scenarios"]
    end_s = int(sc["warmup_s"]) + int(sc["hour_s"])
    corridor = netres.corridor
    summaries = {}
    for name, spec in cfg.scenarios.items():
        h = hour_demand(spec["hour"])
        xml = h.routes_file.read_text("utf-8")
        extra = None
        if "incident" in spec:
            xml = S.insert_before_end(xml, S.incident_xml(spec["incident"], net))
        xml = S.sort_by_depart(xml)
        if "emergency" in spec:
            extra = S.emergency_xml(spec["emergency"], corridor, end_s)
        meta = {
            "hour": spec["hour"],
            "clock": list(D.CLOCK[spec["hour"]]),
            "warmup_s": int(sc["warmup_s"]),
            "measure_s": int(sc["hour_s"]),
            "entry_scale": hour_scale(cfg, spec["hour"]),
            "observed_scale": obs_scale(cfg, spec["hour"]),
            "seeds": {"train": [0, 1, 2], "eval": list(range(1000, 1010))},
            **{k: v for k, v in spec.items() if k in ("incident", "emergency")},
        }
        S.write_scenario(scen_root(cfg) / name, name, spec["label"], xml, extra, end_s, meta)
        summaries[name] = D.summary(h)
    D.write_json(gen / "demand_summary.json", summaries)

    log("6/6 report")
    write_report(cfg, netres, report, summaries, net)
    return {"pilots": netres.pilots, "scenarios": list(summaries), "lights": len(report)}


def write_report(cfg, netres, webster: dict, summaries: dict, net) -> None:
    lines = [
        "# izmir_twin_v1 build report",
        "",
        "GENERATED by `python -m corridor_twin build`; do not edit.",
        "",
        f"- OSM extract sha256 `{netres.sha}`",
        f"- traffic lights: {len(webster)}; pilot controllers: "
        + ", ".join(f"`{k}`" for k in netres.pilots),
        f"- edges: {len(net.getEdges())}; length "
        f"{sum(e.getLength() for e in net.getEdges()) / 1000:.1f} km",
        "",
        "## Signal plans (Webster, ASSUMPTION: estimated, not field plans)",
        "",
        "| Light | Cycle (s) | Greens (s) | Y | Y capped |",
        "|---|---|---|---|---|",
    ]
    for tid, r in sorted(webster.items(), key=lambda kv: (kv[0] not in cfg.raw["pilot"], kv[0])):
        if r.get("cycle_s") is None:
            continue
        lines.append(
            f"| `{tid}` | {r['cycle_s']:g} | {', '.join(map(str, r['greens_s']))} | "
            f"{r['Y']} | {'yes' if r['capped'] else ''} |"
        )
    lines += ["", "## Demand per scenario", "", "| Scenario | Hour | Entry load | Entries (veh/h) |"
              " Buses in/out per h |", "|---|---|---|---|---|"]  # fmt: skip
    for name, s in summaries.items():
        bi = sum(v["in"] for v in s["bus_departures"].values())
        bo = sum(v["out"] for v in s["bus_departures"].values())
        lines.append(
            f"| {name} | {s['hour']} {s['clock'][0]}-{s['clock'][1]} | {s['rho']} | "
            f"{s['entry_total_vph']} | {bi}/{bo} |"
        )
    (cfg.generated_dir / "build_report.md").write_text("\n".join(lines) + "\n", "utf-8")


# ------------------------------------------------------------------ --check
def _normal(path: Path) -> str:
    raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    text = raw.decode("utf-8")
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)  # netconvert writes dates in comments


def compare(a_root: Path, b_root: Path, rels: list[str]) -> list[str]:
    diff = []
    for rel in rels:
        a, b = a_root / rel, b_root / rel
        if not a.exists() or not b.exists() or _normal(a) != _normal(b):
            diff.append(rel)
    return diff


OUTPUTS = ("twin.net.xml.gz", "corridor.yaml")


# Written by `scan` (an input of the build, chosen by hand), not by `build`.
NOT_BUILT = {"capacity_scan.json", "observed_scan.json"}


def committed_files(cfg: TwinConfig) -> tuple[list[str], list[str]]:
    net_dir = cfg.path.parent
    nets = [str(p.relative_to(net_dir)) for p in sorted(net_dir.rglob("*"))
            if p.is_file() and ("generated" in p.parts or p.name in OUTPUTS)
            and p.name not in NOT_BUILT]  # fmt: skip
    # camera_calibrated_* comes from `camera` (a recorded session), not from `build`
    root = cfg.scen_dir
    rels = [p.relative_to(root) for p in sorted(root.rglob("*")) if p.is_file()]
    scen = [str(r) for r in rels if not r.parts[0].startswith("camera_")]
    return nets, scen


def check(cfg: TwinConfig, tmp: Path, log=print) -> list[str]:
    from corridor_twin.config import load_config

    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    twin = load_config(cfg.path, out_root=tmp)
    build(twin, log=log)
    nets, scen = committed_files(cfg)
    return compare(cfg.path.parent, tmp, nets) + [
        f"scenarios/{r}" for r in compare(cfg.scen_dir, tmp / "scenarios", scen)
    ]


def dumps(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)
