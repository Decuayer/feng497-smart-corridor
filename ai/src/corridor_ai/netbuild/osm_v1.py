"""Reproducible build of the PLACEHOLDER fixture osm_alsancak_v1 from a raw OSM extract.

Pipeline (all parameters in ai/sim_fixtures/osm_alsancak_v1/build_config.yaml):

1. raw extract: checked against the recorded SHA-256 (``--download`` fetches a
   fresh one with SUMO's osmGet.py and prints the new checksum to record);
2. urban type map: SUMO's OSM type map with untagged arterial speeds set to
   ``urban_speed.kmh`` (OSM maxspeed tags still win);
3. stage 1: netconvert OSM -> network, with the manual node patch (joins);
4. traffic-light rules (generated, reproducible): each pilot intersection gets
   ONE controller named by its contract id; controllers closer than
   ``tls_rules.merge_within_m`` are merged; single-phase lights are unset;
5. stage 2: netconvert with the generated assignment + manual edge/connection patches;
6. programs: the program of EVERY light is rebuilt from its distinct green states
   (tls_plans.build_plan) and written to generated/tllogic.tll.xml;
7. stage 3: netconvert with the generated + manual tllogic -> final network;
8. checks (netbuild.checks) and the corridor routes (corridor.yaml).

Nothing is edited by hand outside the patch files; generated files are committed
so every change can be reviewed in a diff.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import networkx as nx
import sumolib
import yaml

from corridor_ai.common.config import SignalLimits
from corridor_ai.common.paths import AI_DIR, REPO_ROOT, resolve
from corridor_ai.netbuild.checks import TLSCheck, check_net, resolve_conflicts
from corridor_ai.netbuild.synth import synthesize
from corridor_ai.netbuild.tls_plans import Plan, build_plan, equal_split


def sumo_home() -> Path:
    home = os.environ.get("SUMO_HOME")
    if not home:
        import sumo  # pip eclipse-sumo

        home = sumo.SUMO_HOME
    return Path(home)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], log: Path) -> None:
    with open(log, "w", encoding="utf-8") as fh:
        r = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"command failed ({r.returncode}), see {log}: {' '.join(cmd[:3])} ...")


def netconvert_args(opts: dict[str, Any]) -> list[str]:
    args: list[str] = []
    for k, v in opts.items():
        if isinstance(v, bool):
            args += [f"--{k}", "true" if v else "false"]
        elif isinstance(v, list):
            args += [f"--{k}", ",".join(str(x) for x in v)]
        else:
            args += [f"--{k}", str(v)]
    return args


# ------------------------------------------------------------------ config
@dataclass
class BuildConfig:
    path: Path
    raw: dict[str, Any]

    @property
    def fixture_dir(self) -> Path:
        return self.path.parent

    def fx(self, rel: str) -> Path:
        return self.fixture_dir / rel

    @property
    def osm_file(self) -> Path:
        return resolve(self.raw["osm"]["file"], REPO_ROOT)

    @property
    def work_dir(self) -> Path:
        return resolve(self.raw["outputs"]["work_dir"], AI_DIR)

    @property
    def generated_dir(self) -> Path:
        return self.fx(self.raw["outputs"]["generated_dir"])

    @property
    def net_out(self) -> Path:
        return self.fx(self.raw["outputs"]["net"])

    def patch(self, kind: str) -> Path | None:
        rel = (self.raw.get("patches") or {}).get(kind)
        return self.fx(rel) if rel else None


def load_config(path: str | Path) -> BuildConfig:
    p = resolve(path, Path.cwd())
    return BuildConfig(p, yaml.safe_load(p.read_text("utf-8")))


# ------------------------------------------------------------------ steps
def download(cfg: BuildConfig) -> str:
    """Fetch a fresh extract with osmGet.py (Overpass). Returns its SHA-256."""
    b = cfg.raw["osm"]["bbox"]
    out_dir = cfg.osm_file.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = cfg.osm_file.name.replace("_bbox.osm.xml.gz", "")
    run(
        [
            sys.executable,
            str(sumo_home() / "tools" / "osmGet.py"),
            "-b",
            f"{b['west']},{b['south']},{b['east']},{b['north']}",
            "-s",
            "-z",
            "-p",
            prefix,
            "-d",
            str(out_dir),
        ],
        out_dir / "osmGet.log",
    )
    return sha256(cfg.osm_file)


def write_urban_types(cfg: BuildConfig, out: Path) -> Path:
    src = (sumo_home() / "data" / "typemap" / "osmNetconvert.typ.xml").read_text("utf-8")
    speed = cfg.raw["urban_speed"]["kmh"] / 3.6
    lines = [
        "<types>",
        f"    <!-- generated: untagged urban arterials at "
        f"{cfg.raw['urban_speed']['kmh']} km/h (ASSUMPTION); OSM maxspeed wins -->",
    ]
    for t in cfg.raw["urban_speed"]["types"]:
        m = re.search(rf'<type id="highway\.{re.escape(t)}"[^>]*/>', src)
        if not m:
            raise KeyError(f"type highway.{t} not in SUMO's OSM type map")
        lines.append("    " + re.sub(r'speed="[0-9.]+"', f'speed="{speed:.2f}"', m.group(0)))
    lines.append("</types>")
    out.write_text("\n".join(lines) + "\n", "utf-8")
    return out


def tls_options(cfg: BuildConfig) -> dict[str, Any]:
    return {k: v for k, v in cfg.raw["netconvert"].items() if k.startswith("tls.")}


def _stage1_pass(
    cfg: BuildConfig,
    types: Path,
    node_files: list[Path],
    auto_join: bool,
    out: Path,
    joins_out: Path,
) -> Path:
    opts = dict(cfg.raw["netconvert"])
    opts["junctions.join"] = auto_join
    cmd = [
        "netconvert",
        "--osm-files",
        str(cfg.osm_file),
        "--type-files",
        f"{sumo_home() / 'data' / 'typemap' / 'osmNetconvert.typ.xml'},{types}",
    ]
    if node_files:
        cmd += ["--node-files", ",".join(str(f) for f in node_files)]
    cmd += netconvert_args(opts) + ["--junctions.join-output", str(joins_out), "-o", str(out)]
    run(cmd, out.with_suffix(".log"))
    return out


def read_joins(path: Path) -> list[set[str]]:
    import xml.etree.ElementTree as ET

    return [set(j.get("nodes").split()) for j in ET.parse(path).getroot().iter("join")]


def _merge_sets(sets: list[set[str]]) -> list[set[str]]:
    out: list[set[str]] = []
    for s in sets:
        s = set(s)
        keep = []
        for o in out:
            if o & s:
                s |= o
            else:
                keep.append(o)
        out = keep + [s]
    return sorted(out, key=lambda x: sorted(x)[0])


def short_link_joins(
    net, joins: list[set[str]], controlled: set[str], short_m: float
) -> list[set[str]]:
    """Join sets extended so every node linked to a controlled junction by an edge
    shorter than `short_m` belongs to that junction. Returns the merged join sets."""
    members = {}
    for s in joins:
        for n in net.getNodes():
            if _tokens(n.getID()) & s and n.getID().startswith("cluster"):
                members[n.getID()] = s

    def mem(nid: str) -> set[str]:
        return set(members.get(nid, {nid}))

    new = [set(s) for s in joins]
    for nid in controlled:
        node = net.getNode(nid)
        for e in list(node.getIncoming()) + list(node.getOutgoing()):
            other = e.getFromNode() if e.getToNode() is node else e.getToNode()
            if other.getID() != nid and e.getLength() < short_m:
                new.append(mem(nid) | mem(other.getID()))
    return _merge_sets(new)


def stage1(cfg: BuildConfig, types: Path, out: Path, gen_joins: Path) -> Path:
    """OSM -> network with the manual joins, then (repeatedly) with every node that
    hangs on a pilot/signalised junction by a short edge joined into it."""
    work = cfg.work_dir
    patch = [cfg.patch("nodes")] if cfg.patch("nodes") else []
    net_f = _stage1_pass(cfg, types, patch, True, work / "stage1a.net.xml.gz", work / "joins_a.xml")
    joins = read_joins(work / "joins_a.xml")
    short_m = float(cfg.raw["tls_rules"]["absorb_short_links_m"])
    for k in range(int(cfg.raw["tls_rules"].get("absorb_rounds", 4))):
        net = sumolib.net.readNet(str(net_f), withPrograms=True)
        pilots = resolve_pilots(net, cfg, joins)
        ctl = set(pilots.values()) | {
            c[0].getEdge().getToNode().getID()
            for t in net.getTrafficLights()
            for c in t.getConnections()
        }
        ext = short_link_joins(net, joins, ctl, short_m)
        if k > 0 and ext == joins:
            break
        joins = ext
        lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            "<!-- GENERATED by ai/scripts/build_osm_v1.py: netconvert's joins + the manual",
            "     joins (patches/nodes.nod.xml), extended so no node hangs on a pilot or",
            f"     signalised junction by an edge shorter than {short_m:g} m. -->",
            "<nodes>",
        ]
        lines += [f'    <join nodes="{" ".join(sorted(s))}"/>' for s in joins]
        gen_joins.write_text("\n".join(lines + ["</nodes>"]) + "\n", "utf-8")
        net_f = _stage1_pass(
            cfg, types, [gen_joins], False, work / f"stage1_{k}.net.xml.gz", work / f"joins_{k}.xml"
        )
    else:
        raise RuntimeError("short-link joins did not converge")
    shutil.copy(net_f, out)
    shutil.copy(gen_joins, cfg.work_dir / "joins_final.xml")
    return out


def _tokens(node_id: str) -> set[str]:
    return set(node_id.split("_"))


def resolve_pilots(net, cfg: BuildConfig, joins: list[set[str]] | None = None) -> dict[str, str]:
    """contract id -> node id of the joined junction that contains its seed OSM nodes
    (cluster ids only list some members, so the seed's whole join set is matched)."""
    out = {}
    for cid, spec in cfg.raw["pilot"].items():
        seeds = set(spec["seed"])
        for js in joins or []:
            if js & seeds:
                seeds = seeds | js
        hits = [n.getID() for n in net.getNodes() if _tokens(n.getID()) & seeds]
        if len(hits) != 1:
            raise RuntimeError(f"pilot {cid}: expected 1 joined junction, found {hits}")
        out[cid] = hits[0]
    return out


@dataclass
class TLSRules:
    assign: dict[str, str]  # node id -> tl id
    unset: list[str]
    merged: list[tuple[str, list[str]]] = field(default_factory=list)


def tls_rules(net, cfg: BuildConfig, pilots: dict[str, str]) -> TLSRules:
    rules = cfg.raw["tls_rules"]
    node_tls: dict[str, str] = {}
    for t in net.getTrafficLights():
        for c in t.getConnections():
            node_tls[c[0].getEdge().getToNode().getID()] = t.getID()
    pilot_of = {nid: cid for cid, nid in pilots.items()}
    # groups: one per existing TLS, plus one per pilot node that is not yet a TLS
    groups: dict[str, set[str]] = {}
    for n, t in node_tls.items():
        groups.setdefault(t, set()).add(n)
    for cid, nid in pilots.items():
        if nid not in node_tls:
            groups[f"__pilot_{cid}"] = {nid}
    keys = sorted(groups)
    parent = {k: k for k in keys}

    def find(k: str) -> str:
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    lim = float(rules["merge_within_m"])
    for i, a in enumerate(keys):
        for b in keys[i + 1 :]:
            d = min(
                math.dist(net.getNode(x).getCoord(), net.getNode(y).getCoord())
                for x in groups[a]
                for y in groups[b]
            )
            if d < lim:
                parent[find(a)] = find(b)
    clusters: dict[str, set[str]] = {}
    for k in keys:
        clusters.setdefault(find(k), set()).add(k)
    assign: dict[str, str] = {}
    merged: list[tuple[str, list[str]]] = []
    for members in clusters.values():
        nodes = sorted(set().union(*(groups[k] for k in members)))
        cids = sorted({pilot_of[n] for n in nodes if n in pilot_of})
        if len(cids) > 1:
            raise RuntimeError(f"pilot intersections {cids} would share one controller")
        tl = cids[0] if cids else sorted(k for k in members if not k.startswith("__"))[0]
        if cids or len(members) > 1:
            for n in nodes:
                assign[n] = tl
        if len(members) > 1:
            merged.append((tl, sorted(m.replace("__pilot_", "pilot:") for m in members)))
    unset = []
    if rules.get("unset_single_phase"):
        for t in net.getTrafficLights():
            if any(assign.get(n) for n in groups[t.getID()]):
                continue
            prog = next(iter(t.getPrograms().values()))
            greens = {
                p.state
                for p in prog.getPhases()
                if any(c in "Gg" for c in p.state) and not any(c in "yY" for c in p.state)
            }
            if len(greens) <= 1:
                unset.append(t.getID())
    return TLSRules(assign, sorted(unset), merged)


def write_assign(net, rules: TLSRules, out: Path) -> Path:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<!-- GENERATED by ai/scripts/build_osm_v1.py (tls_rules): do not edit by hand. -->",
        "<nodes>",
    ]
    for nid in sorted(rules.assign):
        x, y = net.getNode(nid).getCoord()
        lines.append(
            f'    <node id="{nid}" x="{x:.2f}" y="{y:.2f}" type="traffic_light" '
            f'tl="{rules.assign[nid]}"/>'
        )
    lines.append("</nodes>")
    out.write_text("\n".join(lines) + "\n", "utf-8")
    return out


def stage2(cfg: BuildConfig, net1: Path, assign: Path, unset: list[str], out: Path) -> Path:
    cmd = ["netconvert", "-s", str(net1), "--node-files", str(assign)]
    for kind, opt in (("edges", "--edge-files"), ("connections", "--connection-files")):
        if cfg.patch(kind):
            cmd += [opt, str(cfg.patch(kind))]
    if unset:
        cmd += ["--tls.unset", ",".join(unset)]
    cmd += netconvert_args(tls_options(cfg))
    cmd += ["--output.street-names", "true", "--output.original-names", "true", "-o", str(out)]
    run(cmd, out.with_suffix(".log"))
    return out


def rebuild_programs(net_file: Path, cfg: BuildConfig, out: Path) -> dict[str, Plan]:
    rules = cfg.raw["tls_rules"]
    limits = SignalLimits(min_green_s=rules["green_s"]["min"], max_green_s=rules["green_s"]["max"])
    net = sumolib.net.readNet(str(net_file), withPrograms=True, withFoes=True)
    plans: dict[str, Plan] = {}
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<!-- GENERATED by ai/scripts/build_osm_v1.py: every light's program rebuilt from its",
        "     distinct green states: green (clamped 10-60 s) -> yellow 3 s -> all-red 1 s.",
        "     Near-duplicate greens dropped (see build_report.md). Do not edit by hand;",
        "     put manual overrides in patches/ (tllogic). -->",
        "<tlLogics>",
    ]
    for t in sorted(net.getTrafficLights(), key=lambda t: t.getID()):
        progs = t.getPrograms()
        prog = progs["0"] if "0" in progs else next(iter(progs.values()))
        nd = int(rules["near_duplicate_max_links"])
        fix = lambda states, t=t: resolve_conflicts(t, states)  # noqa: E731
        plan = build_plan([(p.state, p.duration) for p in prog.getPhases()], limits, nd, fix)
        syn = rules.get("synthesis") or {}
        if syn.get("enabled"):
            states = synthesize(t)
            g = equal_split(len(states), int(syn["cycle_s"]), limits)
            alt = build_plan([(st, g) for st in states], limits, nd, fix, source="synthesized")
            if 2 <= len(alt.greens) < len(plan.greens):  # 1 phase = no control: keep
                plan = alt
        plans[t.getID()] = plan
        lines.append(f'    <tlLogic id="{t.getID()}" type="static" programID="0" offset="0">')
        for state, dur in plan.phases(limits):
            lines.append(f'        <phase duration="{dur}" state="{state}"/>')
        lines.append("    </tlLogic>")
    lines.append("</tlLogics>")
    out.write_text("\n".join(lines) + "\n", "utf-8")
    return plans


def stage3(cfg: BuildConfig, net2: Path, tll: Path, out: Path) -> Path:
    files = [str(tll)] + ([str(cfg.patch("tllogic"))] if cfg.patch("tllogic") else [])
    cmd = [
        "netconvert",
        "-s",
        str(net2),
        "--tllogic-files",
        ",".join(files),
        "--output.street-names",
        "true",
        "--output.original-names",
        "true",
        "-o",
        str(out),
    ]
    run(cmd, cfg.work_dir / "stage3.log")
    return out


# ------------------------------------------------------------------ corridor
def _graph(net, weights: dict[str, float]) -> nx.DiGraph:
    g = nx.DiGraph()
    for e in net.getEdges():
        if not e.allows("passenger"):
            continue
        for o in e.getOutgoing():
            if o.allows("passenger"):
                cls = (o.getType() or "").replace("highway.", "")
                g.add_edge(
                    e.getID(),
                    o.getID(),
                    weight=o.getLength() * weights.get(cls, weights["default"]),
                )
    return g


def corridor_route(
    net, tls_order: list[str], weights: dict[str, float], avoid: set[str] | None = None
) -> list[str]:
    """Weighted shortest route through the lights in order (DP over controlled links).

    Segments never pass through a junction of a light in `avoid` other than the
    segment's own target (no detours through another pilot intersection)."""
    g = _graph(net, weights)
    avoid_nodes = {
        t: {i.getEdge().getToNode().getID() for i, _, _ in net.getTLS(t).getConnections()}
        for t in (avoid or set())
    }
    to_node = {e.getID(): e.getToNode().getID() for e in net.getEdges()}

    def links(tls_id: str) -> list[tuple[str, str]]:
        return sorted(
            {
                (i.getEdge().getID(), o.getEdge().getID())
                for i, o, _ in net.getTLS(tls_id).getConnections()
            }
        )

    best = {lk: (0.0, list(lk)) for lk in links(tls_order[0])}
    for tls in tls_order[1:]:
        nxt: dict[tuple[str, str], tuple[float, list[str]]] = {}
        banned = (
            set().union(*(n for t, n in avoid_nodes.items() if t != tls)) if avoid_nodes else set()
        )
        sub = nx.subgraph_view(g, filter_node=lambda e, b=banned: to_node[e] not in b)
        for prev, (cost, path) in best.items():
            if prev[1] not in sub:
                continue
            dist, paths = nx.single_source_dijkstra(sub, prev[1])
            for lk in links(tls):
                if lk[0] not in dist:
                    continue
                total = cost + dist[lk[0]] + g[lk[0]][lk[1]]["weight"]
                if lk not in nxt or total < nxt[lk][0]:
                    nxt[lk] = (total, path + paths[lk[0]][1:] + [lk[1]])
        if not nxt:
            raise RuntimeError(f"no corridor route reaches {tls}")
        best = nxt
    return min(best.values())[1]


def lights_on_route(net, edges: list[str]) -> list[str]:
    seq: list[str] = []
    for a, b in zip(edges, edges[1:], strict=False):
        for conn in net.getEdge(a).getOutgoing().get(net.getEdge(b), []):
            t = conn.getTLSID()
            if t and (not seq or seq[-1] != t):
                seq.append(t)
    return seq


def build_corridor(net_file: Path, cfg: BuildConfig) -> dict[str, Any]:
    net = sumolib.net.readNet(str(net_file), withPrograms=True)
    c = cfg.raw["corridor"]
    routes = {}
    pilots = set(cfg.raw["pilot"])
    for name, spec in c["routes"].items():
        order = spec["order"]
        edges = corridor_route(net, order, c["class_weight"], avoid=pilots)
        rep = sorted({e for i, e in enumerate(edges) if e in edges[:i]})
        if rep:
            raise RuntimeError(f"corridor {name} repeats edges {rep} (loop)")
        lights = lights_on_route(net, edges)
        missing = [t for t in order if t not in lights]
        if missing or [t for t in lights if t in order] != order:
            raise RuntimeError(f"corridor {name} does not pass {order} in order: {lights}")
        streets = []
        for e in edges:
            nm = net.getEdge(e).getName() or "-"
            if not streets or streets[-1] != nm:
                streets.append(nm)
        routes[name] = {
            "length_m": round(sum(net.getEdge(e).getLength() for e in edges), 1),
            "agents_in_order": [t for t in lights if t in order],
            "background_lights": [t for t in lights if t not in order],
            "streets": streets,
            "edges": edges,
        }
    return {"routes": routes}


# ------------------------------------------------------------------ demand
def build_background(cfg: BuildConfig) -> Path:
    """PLACEHOLDER random background trips (SUMO randomTrips.py, seeded, validated)."""
    spec = cfg.raw["demand"]["background"]
    out = cfg.fx(spec["out"])
    cmd = [
        sys.executable,
        str(sumo_home() / "tools" / "randomTrips.py"),
        "-n",
        str(cfg.net_out),
        "-o",
        str(out),
        "-r",
        str(cfg.work_dir / "background.rou.xml"),  # --validate side output
        "--trip-attributes",
        'departLane="best"',
        "--fringe-start-attributes",
        'departSpeed="max"',
    ]
    for k, v in spec["randomTrips"].items():
        if v is True:
            cmd.append(f"--{k}")
        else:
            cmd += [f"--{k}", str(v)]
    run(cmd, cfg.work_dir / "randomTrips.log")
    for junk in (out.with_suffix(".rou.xml"), out.parent / "osm.passenger.trips.rou.alt.xml"):
        junk.unlink(missing_ok=True)
    return out


# ------------------------------------------------------------------ main
def izum_targets(cfg: BuildConfig, name: str) -> dict[str, float]:
    """Median veh/h of the configured IZUM peak hour per mapped direction. Recomputed
    from IZUM_COUNTS_PATH when it is set; otherwise read from the committed
    generated/<name>_counts.xml (aggregates only, the raw counts stay local)."""
    import os
    import xml.etree.ElementTree as ET

    spec = cfg.raw["demand"]["calibrated"][name]
    out = cfg.generated_dir / f"{name}_counts.xml"
    path = os.environ.get("IZUM_COUNTS_PATH")
    if not path:
        if not out.exists():
            raise FileNotFoundError(f"set IZUM_COUNTS_PATH (see .env.example) to build {name}")
        return {
            e.get("izum_direction"): float(e.get("izum_vph"))
            for e in ET.parse(out).getroot().iter("edge")
        }
    from corridor_ai.forecasting.izum_loader import load_counts

    df = load_counts(path)
    d = df[
        (df.ANA_ARTER_ADI == spec["izum"]["artery"])
        & (df.period == "am")
        & (df.window == spec["izum"]["window"])
    ]
    return {k: float(d[d.ISTIKAMET == k].veh_per_h.median()) for k in spec["edges"]}


def _route_counts(rou: Path, edges: set[str], begin: float, end: float) -> dict[str, int]:
    import xml.etree.ElementTree as ET

    n = dict.fromkeys(edges, 0)
    for _, el in ET.iterparse(rou):
        if el.tag == "vehicle":
            dep = float(el.get("depart", 0))
            r = el.find("route")
            if r is None:  # routeDistribution output of duarouter
                r = el.find("routeDistribution/route")
            if r is not None and begin <= dep < end:
                for e in set(r.get("edges").split()) & edges:
                    n[e] += 1
            el.clear()
    return n


def _boundary(node) -> bool:
    """A node where the network was cut: it connects to a single neighbour node."""
    nb = {e.getFromNode().getID() for e in node.getIncoming()}
    nb |= {e.getToNode().getID() for e in node.getOutgoing()}
    return len(nb - {node.getID()}) == 1


def arterial_candidates(cfg: BuildConfig, spec: dict, count_edges: set[str], out: Path) -> Path:
    """Candidate routes for routeSampler: through traffic of a main artery enters and
    leaves at the network boundary and stays on arterials (+ their links). One
    fastest path per (boundary entry, boundary exit) pair on the arterial graph,
    kept if it passes a count edge. Deterministic (no sampling)."""
    import networkx as nx

    net = sumolib.net.readNet(str(cfg.net_out))
    kinds = tuple(f"highway.{t}" for t in spec["candidates"]["road_types"])
    art = [e for e in net.getEdges() if e.getType().startswith(kinds) and e.allows("passenger")]
    ids = {e.getID() for e in art}
    g = nx.DiGraph()
    for e in art:
        for o in e.getOutgoing():
            if o.getID() in ids and o.allows("passenger"):
                g.add_edge(e.getID(), o.getID(), w=o.getLength() / o.getSpeed())
    entries = sorted(e.getID() for e in art if _boundary(e.getFromNode()) and e.getID() in g)
    exits = {e.getID() for e in art if _boundary(e.getToNode())}
    routes = []
    for src in entries:
        _, paths = nx.single_source_dijkstra(g, src, weight="w")
        for dst in sorted(exits & set(paths)):
            if dst != src and count_edges & set(paths[dst]):
                routes.append(paths[dst])
    missing = [c for c in count_edges if not any(c in r for r in routes)]
    if missing:
        raise RuntimeError(f"no boundary-to-boundary arterial route passes {missing}")
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<routes>"]
    lines += [f'    <route id="c{k}" edges="{" ".join(r)}"/>' for k, r in enumerate(routes)]
    out.write_text("\n".join(lines + ["</routes>"]) + "\n", "utf-8")
    return out


def build_calibrated(cfg: BuildConfig, name: str) -> Path:
    """Calibrated demand scenario `name`: background trips + routeSampler top-up so the
    mapped count edges carry the IZUM AM-peak-hour median (ASSUMPTION mapping)."""
    import xml.etree.ElementTree as ET

    spec = cfg.raw["demand"]["calibrated"][name]
    work, tools = cfg.work_dir, sumo_home() / "tools"
    begin, end = 0, int(cfg.raw["demand"]["background"]["randomTrips"]["end"])
    targets = izum_targets(cfg, name)
    edges = {d: e for d, e in spec["edges"].items()}
    bg = _route_counts(work / "background.rou.xml", set(edges.values()), begin, end)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<!-- GENERATED by ai/scripts/build_osm_v1.py: IZUM Cumhuriyet Blv. AM peak-hour",
        f"     medians ({spec['izum']['window']}, all dates), mapped to edges (ASSUMPTION);",
        "     extra = IZUM - background flow; routeSampler matches `extra`. -->",
        "<data>",
        f'  <interval id="{name}" begin="{begin}" end="{end}">',
    ]
    for d, e in edges.items():
        extra = max(0, round(targets[d] * (end - begin) / 3600) - bg[e])
        lines.append(
            f'    <edge id="{e}" izum_direction="{d}" izum_vph="{targets[d]:g}" '
            f'background="{bg[e]}" entered="{extra}"/>'
        )
    counts = cfg.generated_dir / f"{name}_counts.xml"
    counts.write_text("\n".join(lines + ["  </interval>", "</data>"]) + "\n", "utf-8")
    cand = arterial_candidates(cfg, spec, set(edges.values()), work / f"{name}_candidates.rou.xml")
    sampled = work / f"{name}_sampled.rou.xml"
    run(
        [
            sys.executable,
            str(tools / "routeSampler.py"),
            "-r",
            str(cand),
            "-d",
            str(counts),
            "-o",
            str(sampled),
            "--seed",
            str(spec["seed"]),
            "-b",
            str(begin),
            "-e",
            str(end),
            "--prefix",
            spec["prefix"],
            "-a",
            'departLane="best" departSpeed="max"',
            "--mismatch-output",
            str(work / f"{name}_mismatch.xml"),
        ],
        work / f"{name}_routesampler.log",
    )
    # merge background trips and sampled vehicles (routes shared by id), by departure
    routes: dict[str, str] = {}
    items = []
    bg_root = ET.parse(cfg.fx(cfg.raw["demand"]["background"]["out"])).getroot()
    vtypes = [ET.tostring(v, encoding="unicode").strip() for v in bg_root.iter("vType")]
    for el in bg_root.iter("trip"):
        items.append((float(el.get("depart")), ET.tostring(el, encoding="unicode").strip()))
    for el in ET.parse(sampled).getroot().iter("vehicle"):
        r = el.find("route")
        if r is not None:
            rid = routes.setdefault(r.get("edges"), f"{spec['prefix']}_r{len(routes)}")
            el.remove(r)
            el.set("route", rid)
        items.append((float(el.get("depart")), ET.tostring(el, encoding="unicode").strip()))
    items.sort(key=lambda t: t[0])
    defs = [f"    {v}" for v in vtypes]
    defs += [f'    <route id="{rid}" edges="{edges_}"/>' for edges_, rid in routes.items()]
    out = cfg.fx(spec["out"])
    out.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f"<!-- {spec['label']}: PLACEHOLDER background trips + IZUM top-up (GENERATED "
        f"by ai/scripts/build_osm_v1.py; see generated/{name}_counts.xml) -->\n"
        "<routes>\n" + "\n".join(defs + [f"    {x}" for _, x in items]) + "\n</routes>\n",
        "utf-8",
    )
    return out


@dataclass
class BuildResult:
    pilots: dict[str, str]
    rules: TLSRules
    plans: dict[str, Plan]
    checks: dict[str, TLSCheck]
    corridor: dict[str, Any]
    sha: str


def build(cfg: BuildConfig, fresh_download: bool = False) -> BuildResult:
    if fresh_download:
        sha = download(cfg)
        print(f"downloaded {cfg.osm_file}: sha256 {sha} (record it in build_config.yaml)")
    if not cfg.osm_file.exists():
        raise FileNotFoundError(f"{cfg.osm_file} missing: run with --download")
    sha = sha256(cfg.osm_file)
    if not fresh_download and sha != cfg.raw["osm"]["sha256"]:
        raise RuntimeError(f"{cfg.osm_file}: sha256 {sha} != recorded {cfg.raw['osm']['sha256']}")
    work = cfg.work_dir
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    gen = cfg.generated_dir
    gen.mkdir(parents=True, exist_ok=True)

    types = write_urban_types(cfg, work / "urban.typ.xml")
    net1 = stage1(cfg, types, work / "stage1.net.xml.gz", gen / "joins.nod.xml")
    n1 = sumolib.net.readNet(str(net1), withPrograms=True)
    pilots = resolve_pilots(n1, cfg, read_joins(gen / "joins.nod.xml"))
    rules = tls_rules(n1, cfg, pilots)
    assign = write_assign(n1, rules, gen / "tls_assign.nod.xml")
    net2 = stage2(cfg, net1, assign, rules.unset, work / "stage2.net.xml.gz")
    plans = rebuild_programs(net2, cfg, gen / "tllogic.tll.xml")
    stage3(cfg, net2, gen / "tllogic.tll.xml", cfg.net_out)
    checks = check_net(str(cfg.net_out))
    for cid in cfg.raw["pilot"]:
        if cid not in checks:
            raise RuntimeError(f"pilot {cid} has no traffic light in the final network")
        if len(checks[cid].nodes) != 1:
            raise RuntimeError(f"pilot {cid} controls {len(checks[cid].nodes)} junctions, want 1")
    corridor = build_corridor(cfg.net_out, cfg)
    header = (
        "# PLACEHOLDER corridor routes for osm_alsancak_v1 (GENERATED by\n"
        "# ai/scripts/build_osm_v1.py - do not edit by hand). Both directions pass the\n"
        "# six pilot lights in order along the arterial chain; no edge repeats.\n"
        "# ASSUMPTION: the real pilot corridor is defined by Öykü in simulation/.\n"
    )
    cfg.fx(cfg.raw["outputs"]["corridor"]).write_text(
        header + yaml.safe_dump(corridor, sort_keys=False, allow_unicode=True), "utf-8"
    )
    build_background(cfg)
    for name in cfg.raw["demand"].get("calibrated", {}):
        build_calibrated(cfg, name)
    return BuildResult(pilots, rules, plans, checks, corridor, sha)
