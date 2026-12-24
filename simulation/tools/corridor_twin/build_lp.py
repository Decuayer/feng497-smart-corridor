"""Build of izmir_twin_v2 (demand method `lp`): fixed network, plans, demand and scenarios.

The signal plans and the demand depend on each other (a plan gives green to the flows it
expects; the programme sends flows where there is green), so both alternate for the design hour.
The plans are then frozen: one fixed plan all day, as in the field today (ASSUMPTION), and the
demand of every other hour is solved on that network.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from corridor_twin import demand as D
from corridor_twin import od as O
from corridor_twin import plans as P
from corridor_twin import scenarios as S
from corridor_twin import stops as ST
from corridor_twin.config import TwinConfig
from corridor_twin.network import build_network, finish_network

BASE_TYPES = {
    "car": {"vClass": "passenger", "guiShape": "passenger", "color": "0.8,0.8,0.8"},
    "light_commercial": {"vClass": "delivery", "guiShape": "delivery", "length": 6.5,
                         "maxSpeed": 27.8, "accel": 2.0, "color": "0.6,0.6,0.9"},
    "motorcycle": {"vClass": "motorcycle", "guiShape": "motorcycle", "length": 2.2,
                   "color": "0.9,0.7,0.2"},
    "bus": {"vClass": "bus", "guiShape": "bus", "length": 12, "accel": 1.2, "decel": 4.0,
            "maxSpeed": 20, "color": "0.1,0.6,0.2"},
}  # fmt: skip
MIX = {"car": 0.88, "light_commercial": 0.08, "motorcycle": 0.04}


def vtypes_xml(behaviour: dict[str, Any]) -> str:
    """vTypes with the calibrated driver parameters (`common` for all, then per type) and the
    share of drivers who change route in congestion (`reroute_share`, every `reroute_s`)."""
    common = behaviour.get("common") or {}
    share = float(behaviour.get("reroute_share", 0.0))
    lines, names, probs = [], [], []

    def add(tid: str, base: str, reroute: bool) -> None:
        attrs = {**BASE_TYPES[base], **common, **(behaviour.get(base) or {})}
        text = " ".join(f'{k}="{v}"' for k, v in attrs.items())
        body = f'<param key="has.rerouting.device" value="{str(reroute).lower()}"/>'
        if reroute:
            body += (
                f'<param key="device.rerouting.period" value="{behaviour.get("reroute_s", 180)}"/>'
            )
        lines.append(f'    <vType id="{tid}" {text}>{body}</vType>')

    for base, p in MIX.items():
        if share < 1:
            add(base, base, False)
            names.append(base)
            probs.append(p * (1 - share))
        if share > 0:
            add(f"{base}_informed", base, True)
            names.append(f"{base}_informed")
            probs.append(p * share)
    add("bus", "bus", False)
    lines.append(
        f'    <vTypeDistribution id="mix" vTypes="{" ".join(names)}" '
        f'probabilities="{" ".join(f"{p:.4f}" for p in probs)}"/>'
    )
    return "\n".join(lines)


def bus_lines(cfg: TwinConfig, net, hour: str, end_s: int, stops: dict) -> list[str]:
    if not cfg.raw["demand"].get("buses"):
        return []
    freq, routes = D.bus_frequencies(cfg, hour), D.network_bus_routes(cfg, net)
    dwell = float(cfg.raw["demand"]["buses"]["dwell_s"])
    out = []
    for line in D.bus_xml(freq, routes, end_s):
        if "<route " in line:
            rid = line.split('id="')[1].split('"')[0]
            stop = ST.stop_elements(stops.get(rid, []), dwell)
            line = line.replace("/>", f">{stop}</route>") if stop else line
        out.append(line)
    return out


def bus_stops(cfg: TwinConfig, net) -> dict[str, list[dict[str, Any]]]:
    spec = cfg.raw["demand"].get("buses")
    if not spec:
        return {}
    pos, stops = ST.osm_nodes(cfg.osm_file)
    to_xy = ST.projector(net, pos)
    points = [{**s, "xy": to_xy(*pos[s["id"]])} for s in stops]
    bays = {str(x) for x in spec.get("bays", [])}
    out = {
        f"bus_{g}_{d}": ST.stops_on_route(
            net, r[d], points, float(spec["stop_max_dist_m"]), float(spec["stop_min_spacing_m"])
        )
        for g, r in D.network_bus_routes(cfg, net).items()
        for d in ("in", "out")
    }
    for s in (s for ss in out.values() for s in ss if s["id"] in bays):
        s["bay"] = True  # the bus leaves the lane while it dwells
    return out


def bus_edge_flow(cfg: TwinConfig, net, hour: str) -> dict[str, float]:
    out: dict[str, float] = {}
    freq = D.bus_frequencies(cfg, hour)
    for g, r in D.network_bus_routes(cfg, net).items():
        for d in ("in", "out"):
            for e in r[d]:
                out[e] = out.get(e, 0.0) + freq[g][d]
    return out


def strict_cordon(cfg: TwinConfig) -> bool:
    return bool(cfg.raw["demand"]["lp"].get("strict_cordon", False))


def solve_hour(
    cfg: TwinConfig,
    net,
    routes,
    entries: list[str],
    targets: dict[str, Any],
    hour: str,
    entry_load: float | None = None,
    extra_counts: dict[str, float] | None = None,
    relax: float = 1.0,
    free_green: bool = False,
) -> O.ODResult:
    spec = cfg.raw["demand"]
    lp = spec["lp"]
    load = float(spec["entry_load"][hour] if entry_load is None else entry_load)
    rates = D.entry_rates([net.getEdge(e) for e in entries], spec["entry_rate_veh_h_per_lane"])
    counts = {p["edge"]: p["vph"][hour] for p in targets["points"].values()}
    counts.update(extra_counts or {})
    exits = None
    if lp.get("exit_slack"):
        ends = [net.getEdge(e) for e in sorted({r[-1] for r in routes})]
        exits = D.entry_rates(ends, spec["entry_rate_veh_h_per_lane"])
    buses = bus_edge_flow(cfg, net, hour)  # the counts include the buses
    counts = {e: max(v - buses.get(e, 0.0), 0.0) for e, v in counts.items()}
    return O.solve(
        net, routes, {e: v * load for e, v in rates.items()}, counts,
        float(lp["saturation_veh_h_per_lane"]), float(lp["capacity_use"][hour]) * relax,
        float(lp["max_route_share"]), rates if lp.get("counts_over_entry_load") else None,
        lp.get("delay_steps"), free_green, exits, float(lp.get("exit_slack") or 0),
    )  # fmt: skip


def shape(cfg: TwinConfig) -> list[float]:
    """Factor per 15-min bin: warm-up, the hour (normalised to mean 1), cool-down."""
    sc = cfg.raw["scenarios"]
    hour = [float(x) for x in sc["shape"]["hour"]]
    mean = sum(hour) / len(hour)
    out = [float(x) for x in sc["shape"]["warmup"]] + [x / mean for x in hour]
    return out + [float(x) for x in sc["shape"].get("cooldown", [])]


def horizon_s(cfg: TwinConfig) -> int:
    """Warm-up + measured hour + cool-down (the queues dissolve: recovery time)."""
    sc = cfg.raw["scenarios"]
    return int(sc["warmup_s"]) + int(sc["hour_s"]) + int(sc.get("cooldown_s", 0))


def routes_xml(head: str, vtypes: str, flows: list[str], buses: list[str]) -> str:
    return S.sort_by_depart(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f"<!-- {head} -->\n<routes>\n{vtypes}\n" + "\n".join(flows + buses) + "\n</routes>\n"
    )


def surge_factors(od: O.ODResult, net, spec: dict[str, Any], base: list[float]) -> dict:
    """Route -> bin factors, higher for the routes that use one of the event's streets."""
    streets = set(spec["streets"])
    f = [float(spec["factor"]) if b in spec["bins"] else 1.0 for b in range(len(base))]
    return {
        j: [x * y for x, y in zip(base, f, strict=True)]
        for j, r in enumerate(od.routes)
        if any(net.getEdge(e).getName() in streets for e in r)
    }


@dataclass
class Twin:
    cfg: TwinConfig
    net: Any
    net_file: Path
    routes: list[tuple[str, ...]]
    entries: list[str]
    targets: dict[str, Any]
    stops: dict[str, list[dict[str, Any]]]


def scenario_xml(
    tw: Twin, name: str, spec: dict[str, Any], od: O.ODResult, behaviour: dict[str, Any]
) -> str:
    end_s = horizon_s(tw.cfg)
    base = shape(tw.cfg)
    surge = surge_factors(od, tw.net, spec["surge"], base) if "surge" in spec else None
    flows = O.flow_xml(od, base, int(tw.cfg.raw["demand"]["interval_s"]),
                       factor=float(spec.get("factor", 1.0)), route_shape=surge)  # fmt: skip
    head = (
        f"{tw.cfg.name} {name}: {spec['label']}. O/D programme on the IZUM counts + ESHOT buses. "
        "GENERATED by the corridor_twin build."
    )
    buses = bus_lines(tw.cfg, tw.net, spec["hour"], end_s, tw.stops)
    xml = routes_xml(head, vtypes_xml(behaviour), flows, buses)
    if "kerb_stops" in tw.cfg.raw:
        kerb = S.kerb_stops_xml(tw.cfg.raw["kerb_stops"], tw.net, end_s)
        xml = S.sort_by_depart(S.insert_before_end(xml, kerb))
    if "incident" in spec:
        xml = S.sort_by_depart(S.insert_before_end(xml, S.incident_xml(spec["incident"], tw.net)))
    return xml


def design_network(cfg: TwinConfig, start_net: Path, targets: dict, log=print):
    """Alternate O/D and Webster plans for the design hour; returns net, file and plan report."""
    import sumolib

    work, gen = cfg.work_dir, cfg.generated_dir
    net_file = start_net
    net = sumolib.net.readNet(str(net_file), withPrograms=True)
    routes, entries = O.candidate_routes(net, strict=strict_cordon(cfg))
    hour = cfg.scenarios[cfg.raw["webster"]["design_scenario"]]["hour"]
    end_s = int(cfg.raw["scenarios"]["hour_s"])
    relax = float(cfg.raw["demand"]["lp"]["design_relax"])
    load = cfg.raw["demand"]["lp"].get("design_entry_load")  # None: the load of the hour
    best = None  # (missed vehicles, round): the rounds can oscillate, so keep the best plan
    tll, kept = gen / "tllogic.tll.xml", work / "best.tll.xml"
    report: dict[str, Any] = {}
    latest: dict[str, Any] = {}
    for k in range(int(cfg.raw["demand"]["lp"]["rounds"]) + 1):
        od = solve_hour(cfg, net, routes, entries, targets, hour, entry_load=load)
        missed = 100 * sum(od.wanted_counts[e] - v for e, v in od.counts.items())
        missed += sum(u for _, u in od.entries.values())
        log(f"    round {k}: {O.summary(od)}")
        if k and (best is None or missed < best[0]):  # round 0 runs on the equal-split plans
            best = (missed, k)
            report = latest
            shutil.copy(tll, kept)
        # Webster on flows the old plan already limits would keep starving the same approach:
        # the next plan is designed for demand with relaxed capacities
        want = solve_hour(cfg, net, routes, entries, targets, hour, entry_load=load, relax=relax)
        flows = O.flow_xml(want, [1.0], end_s)
        buses = D.bus_xml(D.bus_frequencies(cfg, hour), D.network_bus_routes(cfg, net), end_s)
        design = work / "design.rou.xml"
        design.write_text(routes_xml("design hour", vtypes_xml({}), flows, buses), "utf-8")
        latest = P.webster_programs(net, work / "initial.tll.xml", design, cfg.raw["webster"], tll)
        net_file = finish_network(cfg, tll)
        net = sumolib.net.readNet(str(net_file), withPrograms=True)
    log(f"    kept the plans of round {best[1]}")
    shutil.copy(kept, tll)
    net_file = finish_network(cfg, tll)
    net = sumolib.net.readNet(str(net_file), withPrograms=True)
    return net, net_file, routes, entries, report


def load_twin(cfg: TwinConfig) -> Twin:
    """The committed twin, without rebuilding the network."""
    import sumolib

    net = sumolib.net.readNet(str(cfg.net_out), withPrograms=True)
    routes, entries = O.candidate_routes(net, strict=strict_cordon(cfg))
    return Twin(cfg, net, cfg.net_out, routes, entries, D.izum_targets(cfg), bus_stops(cfg, net))


def build_lp(cfg: TwinConfig, log=print) -> dict[str, Any]:
    from corridor_twin.build import check_network

    gen = cfg.generated_dir
    log("1/5 network (OSM -> netconvert stages 1-3, with the v2 fixes)")
    res = build_network(cfg)
    targets = D.izum_targets(cfg)
    D.write_json(gen / "izum_targets.json", targets)
    log("2/5 O/D programme and Webster plans for the design hour")
    net, net_file, routes, entries, webster = design_network(cfg, res.net, targets, log)
    D.write_json(gen / "webster.json", webster)
    check_network(cfg, net, net_file)
    log("3/5 bus stops")
    tw = Twin(cfg, net, net_file, routes, entries, targets, bus_stops(cfg, net))
    D.write_json(gen / "bus_stops.json",
                 {r: [{k: s[k] for k in ("id", "name", "lane", "end")} for s in v]
                  for r, v in tw.stops.items()})  # fmt: skip
    log("4/5 scenarios")
    summaries = write_scenarios(tw, res.corridor)
    log("5/5 report")
    write_report(tw, res, webster, summaries)
    return {"pilots": res.pilots, "scenarios": list(summaries), "lights": len(webster)}


def write_scenarios(tw: Twin, corridor: dict[str, Any]) -> dict[str, Any]:
    cfg = tw.cfg
    sc = cfg.raw["scenarios"]
    end_s = horizon_s(cfg)
    hour_end = int(sc["warmup_s"]) + int(sc["hour_s"])
    solved: dict[str, O.ODResult] = {}
    out: dict[str, Any] = {}
    for name, spec in cfg.scenarios.items():
        h = spec["hour"]
        if h not in solved:
            solved[h] = solve_hour(cfg, tw.net, tw.routes, tw.entries, tw.targets, h)
        xml = scenario_xml(tw, name, spec, solved[h], cfg.raw["behaviour"])
        extra = (
            S.emergency_xml(spec["emergency"], corridor, hour_end) if "emergency" in spec else None
        )
        meta = {
            "description": spec["description"],
            "hour": h,
            "clock": list(D.CLOCK[h]),
            "warmup_s": int(sc["warmup_s"]),
            "measure_s": int(sc["hour_s"]),
            "cooldown_s": int(sc.get("cooldown_s", 0)),
            "demand_factor": float(spec.get("factor", 1.0)),
            "observed_scale": 1.0,
            "entry_load": float(cfg.raw["demand"]["entry_load"][h]),
            "time_to_teleport_s": int(sc["time_to_teleport_s"]),
            "seeds": sc["seeds"],
            **{k: v for k, v in spec.items() if k in ("incident", "emergency", "surge")},
        }
        S.write_scenario(cfg.scen_dir / name, name, spec["label"], xml, extra, end_s, meta,
                         twin=cfg.name, teleport_s=int(sc["time_to_teleport_s"]))  # fmt: skip
        out[name] = {"hour": h, "factor": meta["demand_factor"], **O.summary(solved[h])}
    D.write_json(cfg.generated_dir / "demand_summary.json", out)
    return out


def write_report(tw: Twin, res, webster: dict, summaries: dict) -> None:
    cfg, net = tw.cfg, tw.net
    kinds: dict[str, int] = {}
    for *_, t in res.patched:
        kinds[t] = kinds.get(t, 0) + 1
    lines = [
        f"# {cfg.name} build report",
        "",
        f"GENERATED by `python -m corridor_twin --twin {cfg.name} build`; do not edit.",
        "",
        f"- OSM extract sha256 `{res.sha}`",
        f"- traffic lights: {len(webster)}; edges: {len(net.getEdges())}",
        f"- fixed nodes: {kinds.get('traffic_light', 0)} signals, {kinds.get('zipper', 0)} zipper "
        "merges (see ../FIXES.md)",
        "- lights with compatible phases merged (before -> after): "
        + (", ".join(f"`{k}` {a}->{b}" for k, (a, b) in res.merged_phases.items()) or "none"),
        f"- bus stops served: {len({s['id'] for v in tw.stops.values() for s in v})}",
        "",
        "## Signal plans (Webster, ASSUMPTION: estimated, not field plans)",
        "",
        "| Light | Cycle (s) | Greens (s) | Y | Y capped |",
        "|---|---|---|---|---|",
    ]
    for tid, r in sorted(webster.items(), key=lambda kv: (kv[0] not in cfg.raw["pilot"], kv[0])):
        if r.get("cycle_s") is not None:
            lines.append(
                f"| `{tid}` | {r['cycle_s']:g} | {', '.join(map(str, r['greens_s']))} | "
                f"{r['Y']} | {'yes' if r['capped'] else ''} |"
            )
    lines += ["", "## Demand per scenario", "",
              "| Scenario | Hour | Factor | Total (veh/h) | Counts in the solution | Entry load"
              " that does not fit |", "|---|---|---|---|---|---|"]  # fmt: skip
    for name, s in summaries.items():
        lines.append(
            f"| {name} | {s['hour']} | {s['factor']} | {s['total_vph']} | "
            + ", ".join(f"{e} {v:g}" for e, v in s["counts_vph"].items())
            + f" | {s['entries_unmet_vph']} of {s['entries_wanted_vph']} |"
        )
    (cfg.generated_dir / "build_report.md").write_text("\n".join(lines) + "\n", "utf-8")
