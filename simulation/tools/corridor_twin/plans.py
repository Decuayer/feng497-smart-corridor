"""Signal plans of the twin: Webster's method on the design-hour demand.

ASSUMPTION: estimated, not field plans. The municipality's controller plans are not
available. Every light keeps the green states of the build (one per distinct movement
group, conflict-checked) and gets Webster timings from the design-hour lane flows:

* lane flow q_l: the design scenario's route flows, split evenly over the connections
  from an edge to the next one on the route;
* phase ratio y_i = max over lanes served in phase i of q_l / s / k_l (s = saturation flow
  per lane, k_l = number of green phases that serve lane l);
* L = n x lost time per phase, Y = min(sum y_i, max_y); C0 = (1.5 L + 5) / (1 - Y), clamped to
  the configured cycle range and to what n greens of 10-60 s allow;
* g_i = (C - L) x y_i / Y, clamped to 10-60 s. Yellow 3 s and all-red 1 s are unchanged.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

GREEN = "Gg"


@dataclass(frozen=True)
class Limits:
    min_green_s: int = 10
    max_green_s: int = 60
    yellow_s: int = 3
    all_red_s: int = 1


@dataclass(frozen=True)
class WebsterResult:
    cycle_s: float
    greens_s: tuple[int, ...]
    y: tuple[float, ...]
    y_total: float
    capped: bool  # Y was capped (oversaturated design flows)


def webster(
    y: list[float],
    lost_per_phase_s: float,
    limits: Limits,
    cycle_range: tuple[float, float],
    max_y: float,
) -> WebsterResult:
    """Cycle and greens for phase flow ratios `y` (pure; see the module docstring)."""
    n = len(y)
    if n == 0:
        raise ValueError("no green phase")
    lost = n * lost_per_phase_s
    y_sum = sum(y)
    capped = y_sum > max_y
    y_tot = min(y_sum, max_y)
    c0 = (1.5 * lost + 5) / (1 - y_tot) if y_tot < 1 else math.inf
    lo = max(cycle_range[0], n * limits.min_green_s + lost)
    hi = min(cycle_range[1], n * limits.max_green_s + lost)
    cycle = min(max(c0, lo), hi)
    eff = cycle - lost
    shares = [v / y_sum for v in y] if y_sum > 0 else [1 / n] * n
    greens = tuple(
        int(min(max(round(eff * s), limits.min_green_s), limits.max_green_s)) for s in shares
    )
    return WebsterResult(
        round(sum(greens) + lost, 1), greens, tuple(round(v, 4) for v in y), y_tot, capped
    )


def phase_ratios(
    greens: list[str],
    lane_of_link: dict[int, str],
    lane_flow: dict[str, float],
    saturation: float,
) -> list[float]:
    """y_i per green state from lane flows (veh/h) and the link -> incoming-lane map."""
    served = [{lane_of_link[i] for i, c in enumerate(st) if c in GREEN and i in lane_of_link}
              for st in greens]  # fmt: skip
    k = defaultdict(int)
    for lanes in served:
        for ln in lanes:
            k[ln] += 1
    return [
        max((lane_flow.get(ln, 0.0) / saturation / k[ln] for ln in lanes), default=0.0)
        for lanes in served
    ]


def link_flows(routes_file: Path, net) -> dict[str, float]:
    """Incoming-lane flows (veh/h at the measured hour) at every traffic light."""
    root = ET.parse(routes_file).getroot()
    named = {r.get("id"): r.get("edges").split() for r in root.iter("route") if r.get("id")}
    lane_flow: dict[str, float] = defaultdict(float)
    for f in root.iter("flow"):
        m = re.match(r"exp\(([0-9.eE+-]+)\)", f.get("period", ""))
        if not m:
            continue
        rate = float(m.group(1)) * 3600
        share = (float(f.get("end")) - float(f.get("begin"))) / _span(root)
        r = f.find("route")
        edges = r.get("edges").split() if r is not None else named[f.get("route")]
        for a, b in zip(edges, edges[1:], strict=False):
            conns = [
                c for c in net.getEdge(a).getOutgoing().get(net.getEdge(b), []) if c.getTLSID()
            ]
            for c in conns:
                lane_flow[c.getFromLane().getID()] += rate * share / len(conns)
    return dict(lane_flow)


def _span(root) -> float:
    ends = [float(f.get("end")) for f in root.iter("flow")]
    begins = [float(f.get("begin")) for f in root.iter("flow")]
    return max(ends) - min(begins) if ends else 1.0


def read_programs(tll: Path) -> dict[str, list[tuple[str, int]]]:
    out = {}
    for t in ET.parse(tll).getroot().iter("tlLogic"):
        out[t.get("id")] = [
            (p.get("state"), int(float(p.get("duration")))) for p in t.iter("phase")
        ]
    return out


def is_green(state: str) -> bool:
    return any(c in GREEN for c in state) and not any(c in "yY" for c in state)


def webster_programs(
    net, tll_in: Path, routes_file: Path, cfg_w: dict[str, Any], tll_out: Path
) -> dict[str, dict[str, Any]]:
    limits = Limits()
    flows = link_flows(routes_file, net)
    progs = read_programs(tll_in)
    report: dict[str, dict[str, Any]] = {}
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<!-- GENERATED by `python -m corridor_twin build`: Webster timings on the design-hour",
        "     demand (ASSUMPTION: estimated, not field plans). Green states and their order",
        "     come from the network build; green 10-60 s, yellow 3 s, all-red 1 s. -->",
        "<tlLogics>",
    ]
    for tid in sorted(progs):
        phases = progs[tid]
        greens = [s for s, _ in phases if is_green(s)]
        tls = net.getTLS(tid)
        lane_of_link = {i: fl.getID() for fl, _, i in tls.getConnections()}
        if len(greens) > 1:
            y = phase_ratios(greens, lane_of_link, flows, cfg_w["saturation_veh_h_per_lane"])
            res = webster(
                y,
                cfg_w["lost_time_per_phase_s"],
                limits,
                (cfg_w["cycle_s"]["min"], cfg_w["cycle_s"]["max"]),
                cfg_w["max_y_total"],
            )
            new = iter(res.greens_s)
            phases = [(s, next(new) if is_green(s) else d) for s, d in phases]
            report[tid] = {
                "cycle_s": res.cycle_s,
                "greens_s": list(res.greens_s),
                "y": list(res.y),
                "Y": round(sum(res.y), 3),
                "capped": res.capped,
            }
        else:
            report[tid] = {"cycle_s": None, "greens_s": [d for s, d in phases], "note": "1 phase"}
        lines.append(f'    <tlLogic id="{tid}" type="static" programID="0" offset="0">')
        lines += [f'        <phase duration="{d}" state="{s}"/>' for s, d in phases]
        lines.append("    </tlLogic>")
    tll_out.write_text("\n".join(lines + ["</tlLogics>"]) + "\n", "utf-8")
    return report
