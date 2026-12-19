"""S6: operational street measures as variants of the finished twin (recommendation, needs field
decision). Definitions: `measures` in build_config.yaml.

    python -m corridor_twin --twin izmir_twin_v2 measures

Each variant is the committed network plus one patch; every other lane, length and signal plan
stays identical (checked). Variants are written to `.cache/build_v2/measures/<name>/` and are
not committed: they are rebuilt from the config.
"""

from __future__ import annotations

import gzip
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from corridor_twin import demand as D
from corridor_twin.config import TwinConfig

YELLOW_S, ALL_RED_S = 3, 1


def node_xml(net, nodes: list[str], kind: str) -> str:
    rows = []
    for n in nodes:
        x, y = net.getNode(n).getCoord()
        rows.append(f'  <node id="{n}" x="{x:.2f}" y="{y:.2f}" type="{kind}"/>')
    return "<nodes>\n" + "\n".join(rows) + "\n</nodes>\n"


def turn_xml(bans: list[dict[str, str]]) -> str:
    rows = [f'  <delete from="{b["from"]}" to="{b["to"]}"/>' for b in bans]
    return "<connections>\n" + "\n".join(rows) + "\n</connections>\n"


def bus_bays(routes_xml: str, stops: set[str] | None = None) -> str:
    """Buses leave the lane while they dwell (`parking`), at all stops or at the listed ends."""

    def one(m: re.Match) -> str:
        tag = m.group(0)
        if stops is not None and not any(s in tag for s in stops):
            return tag
        return tag if "parking=" in tag else tag.replace("<stop ", '<stop parking="true" ', 1)

    return re.sub(r"<stop [^>]*/>", one, routes_xml)


def signal_program(tls: ET.Element, cycle_s: int) -> None:
    """Equal greens with the safe 3 s yellow and 1 s all-red for a newly signalised merge."""
    greens = [p.get("state") for p in tls.iter("phase")
              if any(c in "Gg" for c in p.get("state")) and "y" not in p.get("state")]  # fmt: skip
    for p in list(tls.iter("phase")):
        tls.remove(p)
    green = round(cycle_s / len(greens)) - YELLOW_S - ALL_RED_S
    for s in greens:
        for dur, state in ((green, s), (YELLOW_S, re.sub("[Gg]", "y", s)),
                           (ALL_RED_S, "r" * len(s))):  # fmt: skip
            ET.SubElement(tls, "phase", duration=str(green if dur == green else dur), state=state)


def _convert(src: Path, out: Path, args: list[str]) -> None:
    r = subprocess.run(["netconvert", "-s", str(src), *args, "-o", str(out)], capture_output=True,
                       text=True)  # fmt: skip
    if r.returncode:
        raise RuntimeError(f"netconvert: {r.stderr[-400:]}")


def programs(net) -> dict[str, list[tuple[float, str]]]:
    return {t.getID(): [(p.duration, p.state)
                        for p in next(iter(t.getPrograms().values())).getPhases()]
            for t in net.getTrafficLights()}  # fmt: skip


def build_measure(cfg: TwinConfig, name: str, spec: dict[str, Any], base) -> dict[str, Any]:
    import sumolib

    out = cfg.work_dir / "measures" / name
    out.mkdir(parents=True, exist_ok=True)
    net_file, args = cfg.net_out, []
    if "node_type" in spec:
        (out / "patch.nod.xml").write_text(
            node_xml(base, spec["node_type"]["nodes"], spec["node_type"]["type"]), "utf-8"
        )
        args += ["--node-files", str(out / "patch.nod.xml")]
    if "ban_turns" in spec:
        (out / "patch.con.xml").write_text(turn_xml(spec["ban_turns"]), "utf-8")
        args += ["--connection-files", str(out / "patch.con.xml")]
    if args:
        net_file = out / "twin.net.xml.gz"
        _convert(cfg.net_out, net_file, args)
        new = set(programs(sumolib.net.readNet(str(net_file), withPrograms=True)))
        new -= set(programs(base))
        if new:
            root = ET.parse(gzip.open(net_file)).getroot()
            for tl in root.iter("tlLogic"):
                if tl.get("id") in new:
                    signal_program(tl, int(spec["node_type"]["cycle_s"]))
            with gzip.open(net_file, "wb") as fh:
                ET.ElementTree(root).write(fh, encoding="utf-8", xml_declaration=True)
        _check(base, sumolib.net.readNet(str(net_file), withPrograms=True), spec, new)
    return {"label": spec["label"], "cost_tier": spec["cost_tier"], "net": str(net_file),
            "bus_bays": bool(spec.get("bus_bays")), "note": spec.get("note", "")}  # fmt: skip


def _check(base, net, spec: dict[str, Any], new: set[str]) -> None:
    """A measure changes what it names and nothing else."""
    for e in base.getEdges():
        if abs(net.getEdge(e.getID()).getLength() - e.getLength()) > 0.05:
            raise RuntimeError(f"edge {e.getID()} changed its length")
    touched = {net.getEdge(b["from"]).getToNode().getID() for b in spec.get("ban_turns", [])}
    now = programs(net)
    for t, p in programs(base).items():
        nodes = {c[0].getEdge().getToNode().getID() for c in base.getTLS(t).getConnections()}
        if now.get(t) != p and not nodes & touched:
            raise RuntimeError(f"light {t} changed its plan")
    if new and "node_type" not in spec:
        raise RuntimeError(f"unexpected new lights {sorted(new)}")


def build_measures(cfg: TwinConfig, log=print) -> dict[str, Any]:
    import sumolib

    base = sumolib.net.readNet(str(cfg.net_out), withPrograms=True)
    out = {}
    for name, spec in (cfg.raw.get("measures") or {}).items():
        out[name] = build_measure(cfg, name, spec, base)
        log(f"{name}: {spec['label']}")
    D.write_json(cfg.work_dir / "measures" / "measures.json", out)
    return out
