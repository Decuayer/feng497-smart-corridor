#!/usr/bin/env python3
"""Validation of the PLACEHOLDER fixture osm_alsancak_v1 against v0 (Phase 4).

    python ai/scripts/validate_osm_v1.py [--seeds 1000 1001 1002 1003 1004] [--jobs 10]

Writes ai/sim_fixtures/osm_alsancak_v1/validation/report.md (+ CSV tables):

1. structure: passenger-graph connectivity, dead ends, short multi-lane edges,
   corridor routes (connected both ways, no loops, the six lights mapped);
2. signals: every light's program checked against the foe matrix and the timing
   rules, and every green state reached by the PhaseMachine;
3. lane audit: approaches of the six pilot lights in full (OSM lanes / turn:lanes vs
   network lanes and turn movements), every other light summarised;
4. simulation health: fixed-time, 1 h after a 300 s warm-up, demand 1.0, the given
   seeds, on osm_corridor (v0) and osm_corridor_v1: teleports by cause, gridlock,
   collisions, emergency braking/stops, mean waiting overall and per pilot light.

All numbers are measured here; nothing is estimated. Placeholder fixtures only.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import networkx as nx
import pandas as pd
import sumolib
import yaml

from corridor_ai.common.config import SignalLimits, load_experiment_config
from corridor_ai.common.paths import FIXTURE_DIR, REPO_ROOT, RUNS_DIR
from corridor_ai.common.registry import load_fixture
from corridor_ai.netbuild.checks import check_net
from corridor_ai.sim.phase_machine import PhaseMachine
from corridor_ai.sim.tls_model import load_tls_models

V1 = FIXTURE_DIR / "osm_alsancak_v1"
OUT = V1 / "validation"
SCEN = {"v0": "osm_corridor", "v1": "osm_corridor_v1"}
# health also runs the IZUM-calibrated morning peaks (same network as v1)
HEALTH = {
    **SCEN,
    "v1_am_peak": "osm_corridor_v1_am_peak",
    "v1_am_peak_stress (STRESS TEST)": "osm_corridor_v1_am_peak_stress",
}
PILOTS = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"]
GRIDLOCK_JAM_TELEPORTS = 10  # a run counts as gridlocked with >= this many jam teleports
# (vehicles still running / not yet inserted at the end are reported separately: under a
# high demand they measure oversaturated entries, not a jammed network)


# ------------------------------------------------------------------ worker
def worker(scenario: str, seed: int, out: Path) -> None:
    """One fixed-time run with SUMO warnings, statistics and edge data written to `out`."""
    from corridor_ai.marl.evaluate import run_plan_controller

    out.mkdir(parents=True, exist_ok=True)
    cfg0 = load_experiment_config()
    end = cfg0.sim.warmup_s + 3600
    add = out / f"edgedata_{seed}.add.xml"
    add.write_text(
        f'<additional><edgeData id="ed" file="edgedata_{seed}.xml" '
        f'begin="{cfg0.sim.warmup_s}" end="{end}" excludeEmpty="true"/></additional>\n'
    )
    cfg = load_experiment_config(
        overrides={
            "fixture": scenario,
            "sim.horizon_s": 3600,
            "sim.warnings": True,
            "sim.extra_args": [
                "--error-log",
                str(out / f"warnings_{seed}.log"),
                "--statistic-output",
                str(out / f"stats_{seed}.xml"),
                "--additional-files",
                str(add),
            ],
        }
    )
    m = run_plan_controller(load_fixture(scenario), cfg, "fixed_time", seed, 1.0, out / "sumo")
    (out / f"metrics_{seed}.json").write_text(json.dumps(m, indent=1))


# ------------------------------------------------------------------ helpers
def md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r.values) + " |")
    return "\n".join(lines)


def pgraph(net) -> nx.DiGraph:
    g = nx.DiGraph()
    for e in net.getEdges():
        if e.allows("passenger"):
            g.add_node(e.getID())
            for o in e.getOutgoing():
                if o.allows("passenger"):
                    g.add_edge(e.getID(), o.getID())
    return g


def tls_nodes(net, tid: str) -> set[str]:
    return {c[0].getEdge().getToNode().getID() for c in net.getTLS(tid).getConnections()}


# ------------------------------------------------------------------ 1. structure
def structure(name: str, scenario: str) -> tuple[dict, list[dict]]:
    fx = load_fixture(scenario)
    net = sumolib.net.readNet(str(fx.net), withPrograms=True)
    g = pgraph(net)
    scc = sorted(nx.strongly_connected_components(g), key=len, reverse=True)
    main = scc[0]
    dead = [e for e in g if g.out_degree(e) == 0]
    short = [e.getID() for e in net.getEdges() if e.getLength() < 2 and e.getLaneNumber() > 1]
    net_row = {
        "fixture": name,
        "passenger edges": g.number_of_nodes(),
        "strongly connected parts": len(scc),
        "edges in largest part": f"{len(main)} ({100 * len(main) / g.number_of_nodes():.1f} %)",
        "dead-end edges": len(dead),
        "edges < 2 m with > 1 lane": len(short),
        "traffic lights": len(net.getTrafficLights()),
        "six pilots mapped": sum(
            net.getTLS(t) is not None
            for t in fx.agents.values()
            if t in {x.getID() for x in net.getTrafficLights()}
        ),
    }
    routes = []
    lights = {t.getID() for t in net.getTrafficLights()}
    for rname, edges in fx.corridor_routes.items():
        rep = sorted({e for i, e in enumerate(edges) if e in edges[:i]})
        outside = [e for e in edges if e not in main]
        deadend = [e for e in edges[:-1] if g.out_degree(e) == 0]
        passed = []
        for a, b in zip(edges, edges[1:], strict=False):
            for c in net.getEdge(a).getOutgoing().get(net.getEdge(b), []):
                if c.getTLSID() and (not passed or passed[-1] != c.getTLSID()):
                    passed.append(c.getTLSID())
        inv = {v: k for k, v in fx.agents.items()}
        routes.append(
            {
                "fixture": name,
                "route": rname,
                "length km": round(sum(net.getEdge(e).getLength() for e in edges) / 1000, 2),
                "edges": len(edges),
                "repeated edges": len(rep),
                "edges outside largest part": len(outside),
                "dead ends on route": len(deadend),
                "pilots passed in order": " → ".join(inv[t] for t in passed if t in inv),
                "other lights on route": sum(t not in inv for t in passed),
                "pilot TLS exist": all(t in lights for t in fx.agents.values()),
            }
        )
    # both routes in one strongly connected part = corridor connected in both directions
    ends = [r[0] for r in fx.corridor_routes.values()]
    net_row["corridor connected both ways"] = all(e in main for e in ends)
    return net_row, routes


# ------------------------------------------------------------------ 2. signals
def signals(net_file: Path, agents: dict[str, str]) -> tuple[pd.DataFrame, dict]:
    limits = SignalLimits()
    checks = check_net(str(net_file), limits)
    models = load_tls_models(net_file)
    inv = {v: k for k, v in agents.items()}
    rows = []
    for tid, c in sorted(checks.items(), key=lambda kv: (kv[0] not in inv, kv[0])):
        m = models[tid]
        # PhaseMachine: request every green in turn; each must be displayed
        pm = PhaseMachine(tid, m.green_states, limits)
        served = set()
        for k in list(range(m.n_phases)) * 2:
            pm.request(k)
            for _ in range(limits.max_green_s + limits.yellow_s + limits.all_red_s + 2):
                if pm.next_state() == m.green_states[k]:
                    served.add(k)
                    break
        rows.append(
            {
                "light": f"**{inv[tid]}**" if tid in inv else f"`{tid}`",
                "links": c.n_links,
                "green phases": c.n_greens,
                "G/G foe conflicts": len(c.gg_conflicts),
                "permissive overlaps without yield": len(c.unyielded),
                "lanes never green": len(c.unserved_lanes),
                "timing issues": len(c.timing),
                "greens served by PhaseMachine": f"{len(served)}/{m.n_phases}",
            }
        )
    df = pd.DataFrame(rows)
    tot = {
        "lights": len(df),
        "G/G": int(df["G/G foe conflicts"].sum()),
        "unyielded": int(df["permissive overlaps without yield"].sum()),
        "unserved": int(df["lanes never green"].sum()),
        "timing": int(df["timing issues"].sum()),
        "pm_ok": int(
            sum(s.split("/")[0] == s.split("/")[1] for s in df["greens served by PhaseMachine"])
        ),
    }
    return df, tot


# ------------------------------------------------------------------ 3. lane audit
TURN = {
    "left": {"l", "L"},
    "slight_left": {"l", "L", "s"},
    "sharp_left": {"l"},
    "through": {"s"},
    "right": {"r", "R"},
    "slight_right": {"r", "R", "s"},
    "sharp_right": {"r"},
    "reverse": {"t"},
    "merge_to_left": {"s"},
    "merge_to_right": {"s"},
    "none": {"s"},
    "": {"s"},
}


def osm_way_tags(osm: Path) -> dict[str, dict]:
    tags = {}
    for _, el in ET.iterparse(gzip.open(osm)):
        if el.tag == "way":
            t = {k.get("k"): k.get("v") for k in el.findall("tag")}
            if "highway" in t:
                tags[el.get("id")] = t
            el.clear()
        elif el.tag == "node":
            el.clear()
    return tags


def way_of(edge) -> str:
    return re.sub(r"#.*$", "", edge.getID().lstrip("-"))


def osm_dir_tags(tags: dict, forward: bool) -> tuple[str | None, str | None]:
    ow = tags.get("oneway", "no")
    if ow in ("yes", "true", "1", "-1"):
        return tags.get("lanes"), tags.get("turn:lanes")
    sfx = "forward" if forward else "backward"
    return tags.get(f"lanes:{sfx}"), tags.get(f"turn:lanes:{sfx}")


REVERSE_DEG = 140.0


def _heading(shape) -> float:
    (x0, y0), (x1, y1) = shape
    return math.degrees(math.atan2(y1 - y0, x1 - x0))


def movement(conn) -> str:
    """netconvert's direction, except a movement turning by more than REVERSE_DEG is a
    reversal 't': inside a joined square netconvert labels some of them 'r' although
    they leave from the leftmost lane and go back around the square."""
    a = _heading(conn.getFrom().getShape()[-2:])
    b = _heading(conn.getTo().getShape()[:2])
    turn = (b - a + 540) % 360 - 180
    return "t" if abs(turn) > REVERSE_DEG else conn.getDirection()


def lane_audit(net_file: Path, osm: Path, agents: dict[str, str]):
    net = sumolib.net.readNet(str(net_file), withPrograms=True)
    tags = osm_way_tags(osm)
    inv = {v: k for k, v in agents.items()}
    detail, summary = [], []
    for t in sorted(net.getTrafficLights(), key=lambda t: (t.getID() not in inv, t.getID())):
        per_lane: dict = defaultdict(lambda: defaultdict(set))
        for in_lane, out_lane, _ in t.getConnections():
            for c in in_lane.getOutgoing():
                if c.getToLane() == out_lane:
                    per_lane[in_lane.getEdge()][in_lane.getIndex()].add(movement(c))
        n_app = n_mis = n_turn = n_check = n_cross = 0
        for e, lanes in sorted(per_lane.items(), key=lambda kv: kv[0].getID()):
            wid = way_of(e)
            tg = tags.get(wid, {})
            osm_lanes, osm_turn = osm_dir_tags(tg, not e.getID().startswith("-"))
            n = e.getLaneNumber()
            moves = " | ".join(
                f"{i}:{''.join(sorted(lanes.get(i, set()))) or '–'}" for i in range(n)
            )
            if osm_lanes and osm_lanes.isdigit():
                lane_status = "match" if int(osm_lanes) == n else "**MISMATCH**"
            else:
                lane_status = "OSM untagged (type default)"
            if osm_turn:
                toks = osm_turn.split("|")[::-1]  # OSM: left to right; SUMO lane 0 = rightmost
                ok = len(toks) == n and all(
                    lanes.get(i, set()) - {"t"}
                    <= set().union(*(TURN.get(x, {"s"}) for x in tok.split(";")))
                    for i, tok in enumerate(toks)
                )
                turn_status = "matches OSM turn:lanes" if ok else "**differs from OSM turn:lanes**"
                n_turn += 1
            else:
                turn_status = "needs imagery check (no OSM turn:lanes)"
                n_check += 1
            # lanes cross: a left turn from a lane to the right of a lane that turns right
            cross = any(
                lanes.get(i, set()) & {"l", "L"} and lanes.get(j, set()) & {"r", "R"}
                for i in range(n)
                for j in range(i + 1, n)
            )
            n_app += 1
            n_cross += cross
            n_mis += lane_status == "**MISMATCH**"
            if t.getID() in inv:
                detail.append(
                    {
                        "pilot": inv[t.getID()],
                        "approach edge": f"`{e.getID()}`",
                        "street": e.getName() or "–",
                        "OSM way": wid if tg else "–",
                        "OSM lanes": osm_lanes or "–",
                        "net lanes": n,
                        "lane count": lane_status,
                        "movements per lane (0 = rightmost)": moves,
                        "OSM turn:lanes": osm_turn or "–",
                        "turn lanes": turn_status,
                        "lanes cross": "**yes**" if cross else "no",
                    }
                )
        summary.append(
            {
                "light": f"**{inv[t.getID()]}**" if t.getID() in inv else f"`{t.getID()}`",
                "approaches": n_app,
                "lane-count mismatches vs OSM": n_mis,
                "approaches with OSM turn:lanes": n_turn,
                "approaches needing imagery check": n_check,
                "approaches whose lanes cross": n_cross,
            }
        )
    return pd.DataFrame(detail), pd.DataFrame(summary)


# ------------------------------------------------------------------ 4. health
def health(
    work: Path, seeds: list[int], jobs: int
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    tasks = [(v, s) for v in HEALTH for s in seeds]

    def one(task):
        v, s = task
        d = work / v.split()[0]
        if (d / f"metrics_{s}.json").exists():
            return
        r = subprocess.run(
            [sys.executable, __file__, "--worker", HEALTH[v], str(s), str(d)],
            capture_output=True,
            text=True,
        )
        if r.returncode:
            raise RuntimeError(f"{v} seed {s} failed:\n{r.stderr[-2000:]}")

    with ThreadPoolExecutor(jobs) as ex:
        list(ex.map(one, tasks))
    runs, inter, hot = [], [], Counter()
    for v, s in tasks:
        d = work / v.split()[0]
        m = json.loads((d / f"metrics_{s}.json").read_text())
        st = ET.parse(d / f"stats_{s}.xml").getroot()
        tp, sf, vh = (
            st.find("teleports").attrib,
            st.find("safety").attrib,
            st.find("vehicles").attrib,
        )
        jam = int(tp.get("jam", 0))
        running = int(vh.get("running", 0))
        runs.append(
            {
                "fixture": v,
                "seed": s,
                "inserted": int(vh["inserted"]),
                "arrived": int(m["arrived"]),
                "running at end": running,
                "not inserted at end": int(vh.get("waiting", 0)),
                "teleports": int(tp["total"]),
                "jam": jam,
                "yield": int(tp.get("yield", 0)),
                "wrong lane": int(tp.get("wrongLane", 0)),
                "gridlock": jam >= GRIDLOCK_JAM_TELEPORTS,
                "collisions": int(sf["collisions"]),
                "emergency braking": int(sf["emergencyBraking"]),
                "emergency stops": int(sf["emergencyStops"]),
                "mean waiting s": round(m["mean_waiting_time_s"], 1),
                "safety violations": int(m["safety_violations"]),
                "drift": int(m["drift_mismatches"]),
            }
        )
        for line in open(d / f"warnings_{s}.log", encoding="utf-8", errors="replace"):
            mt = re.search(r"Teleporting vehicle .*?\((.*?)\), lane='(.*?)'", line)
            if mt:
                hot[(v, mt.group(2), mt.group(1))] += 1
        fx = load_fixture(HEALTH[v])
        net = _net(fx.net)
        ed = {e.get("id"): e for e in ET.parse(d / f"edgedata_{s}.xml").getroot().iter("edge")}
        for cid in PILOTS:
            tid = fx.agents[cid]
            ins = {c[0].getEdge().getID() for c in net.getTLS(tid).getConnections()}
            wt = sum(float(ed[e].get("waitingTime", 0)) for e in ins if e in ed)
            left = sum(float(ed[e].get("left", 0)) for e in ins if e in ed)
            inter.append({"fixture": v, "seed": s, "pilot": cid, "wait": wt, "left": left})
    rdf = pd.DataFrame(runs)
    idf = pd.DataFrame(inter).groupby(["fixture", "pilot"])[["wait", "left"]].sum().reset_index()
    idf["mean waiting per vehicle s"] = (idf["wait"] / idf["left"]).round(1)
    idf["vehicles served (all seeds)"] = idf["left"].astype(int)
    hdf = pd.DataFrame(
        [
            {"fixture": v, "lane": f"`{ln}`", "cause": c, "teleports": k}
            for (v, ln, c), k in hot.most_common()
        ]
    )
    return rdf, idf, hdf


_NETS: dict = {}


def _net(path):
    if str(path) not in _NETS:
        _NETS[str(path)] = sumolib.net.readNet(str(path), withPrograms=True)
    return _NETS[str(path)]


# ------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--seeds", nargs="+", type=int, default=[1000, 1001, 1002, 1003, 1004])
    p.add_argument("--jobs", type=int, default=10)
    p.add_argument("--work", type=Path, default=RUNS_DIR / "validate_osm_v1")
    p.add_argument("--worker", nargs=3, metavar=("SCENARIO", "SEED", "DIR"))
    p.add_argument("--fresh", action="store_true", help="rerun the simulations")
    a = p.parse_args(argv)
    if a.worker:
        worker(a.worker[0], int(a.worker[1]), Path(a.worker[2]))
        return 0
    if a.fresh and a.work.exists():
        import shutil

        shutil.rmtree(a.work)
    OUT.mkdir(parents=True, exist_ok=True)
    build = yaml.safe_load((V1 / "build_config.yaml").read_text("utf-8"))
    osm = REPO_ROOT / build["osm"]["file"]
    fx1 = load_fixture("osm_corridor_v1")

    srows, rrows = [], []
    for name, scen in SCEN.items():
        n, r = structure(name, scen)
        srows.append(n)
        rrows += r
    sdf, rdf_routes = pd.DataFrame(srows), pd.DataFrame(rrows)
    sig, sig_tot = signals(fx1.net, fx1.agents)
    sig0, sig0_tot = signals(load_fixture("osm_corridor").net, load_fixture("osm_corridor").agents)
    detail, summary = lane_audit(fx1.net, osm, fx1.agents)
    runs, inter, hot = health(a.work, a.seeds, a.jobs)

    for df, nm in (
        (sdf, "structure"),
        (rdf_routes, "corridor_routes"),
        (sig, "signals"),
        (detail, "lane_audit_pilots"),
        (summary, "lane_audit_all"),
        (runs, "health_runs"),
        (inter, "health_per_pilot"),
        (hot, "teleport_hotspots"),
    ):
        df.to_csv(OUT / f"{nm}.csv", index=False)

    agg = (
        runs.groupby("fixture")
        .agg(
            **{
                "seeds": ("seed", "count"),
                "teleports (total)": ("teleports", "sum"),
                "jam": ("jam", "sum"),
                "yield": ("yield", "sum"),
                "wrong lane": ("wrong lane", "sum"),
                "gridlocked runs": ("gridlock", "sum"),
                "collisions": ("collisions", "sum"),
                "emergency braking": ("emergency braking", "sum"),
                "emergency stops": ("emergency stops", "sum"),
                "mean waiting s (mean of seeds)": ("mean waiting s", "mean"),
                "vehicles inserted (mean)": ("inserted", "mean"),
                "not inserted at end (mean)": ("not inserted at end", "mean"),
                "safety violations": ("safety violations", "sum"),
                "drift mismatches": ("drift", "sum"),
            }
        )
        .reset_index()
    )
    agg["mean waiting s (mean of seeds)"] = agg["mean waiting s (mean of seeds)"].round(1)
    agg["vehicles inserted (mean)"] = agg["vehicles inserted (mean)"].round(0).astype(int)
    agg["not inserted at end (mean)"] = agg["not inserted at end (mean)"].round(0).astype(int)
    piv = inter.pivot(index="pilot", columns="fixture", values="mean waiting per vehicle s")
    piv = piv[list(HEALTH)].reindex(PILOTS).reset_index()
    piv.columns = ["pilot"] + [f"{v} mean waiting per vehicle (s)" for v in HEALTH]

    seeds = ", ".join(map(str, a.seeds))
    lines = [
        "# osm_alsancak_v1 validation (Phase 4)",
        "",
        "> **PLACEHOLDER fixtures** (v0 = osm_corridor, v1 = osm_corridor_v1), not the real "
        "digital twin. All numbers are measured by `ai/scripts/validate_osm_v1.py`; relative "
        "comparison only. Map data © OpenStreetMap contributors, ODbL 1.0.",
        "",
        "## 1. Structure",
        "",
        md_table(sdf),
        "",
        "Corridor routes:",
        "",
        md_table(rdf_routes),
        "",
        "## 2. Signal correctness (v1, every light)",
        "",
        f"- Lights: {sig_tot['lights']}; G/G foe conflicts: **{sig_tot['G/G']}**; permissive "
        f"overlaps without a yield: **{sig_tot['unyielded']}**; lanes never green: "
        f"**{sig_tot['unserved']}**; timing issues (green 10–60 s, yellow 3 s, all-red 1 s): "
        f"**{sig_tot['timing']}**; lights whose every green the PhaseMachine reaches: "
        f"**{sig_tot['pm_ok']}/{sig_tot['lights']}**.",
        f"- v0 for comparison: {sig0_tot['lights']} lights, timing issues {sig0_tot['timing']}, "
        f"G/G {sig0_tot['G/G']}, permissive overlaps without yield {sig0_tot['unyielded']}.",
        f"- Simulation (section 4): safety violations v1 = "
        f"{int(runs[runs.fixture == 'v1']['safety violations'].sum())}, drift mismatches v1 = "
        f"{int(runs[runs.fixture == 'v1']['drift'].sum())}.",
        "",
        md_table(sig),
        "",
        "## 3. Lane audit",
        "",
        "Six pilot lights, every approach. Movements per lane from the network "
        "(s through, l/L left, r/R right, t U-turn; lane 0 = rightmost). OSM tags from the "
        "raw extract. **needs imagery check** = OSM has no `turn:lanes`, so the lane-to-"
        "movement assignment was guessed by netconvert. **lanes cross** = a lane with a left turn "
        "lies to the right of a lane with a right turn (implausible; review first). Movements "
        f"turning by more than {REVERSE_DEG:g}° count as reversals (t): netconvert labels some "
        "reversals around a joined square as right turns.",
        "",
        md_table(detail),
        "",
        "All lights (summary):",
        "",
        md_table(summary),
        "",
        "## 4. Simulation health",
        "",
        f"Fixed-time on every light, 3600 s after a 300 s warm-up, demand scale 1.0, seeds "
        f"{seeds}. Gridlock = ≥ {GRIDLOCK_JAM_TELEPORTS} jam teleports in a run. 'not inserted "
        "at end' = vehicles still waiting to enter (oversaturated entries). "
        "v0 alsancak_station / konak_pier are v0's nodes (not A1 / K1).",
        "",
        md_table(agg),
        "",
        "Mean waiting per pilot light (edgeData on its approach edges: total waiting time / "
        "vehicles that left the approach, all seeds):",
        "",
        md_table(piv),
        "",
        "Per run:",
        "",
        md_table(runs),
        "",
        "Teleport hotspots:",
        "",
        md_table(hot.groupby("fixture").head(10)) if len(hot) else "No teleports.",
        "",
    ]
    (OUT / "report.md").write_text("\n".join(lines), "utf-8")
    print("\n".join(lines[:4]))
    print(md_table(agg))
    print(md_table(piv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
