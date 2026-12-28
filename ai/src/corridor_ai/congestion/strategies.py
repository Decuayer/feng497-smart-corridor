"""The strategy portfolio by name, e.g. `b1`, `s1_acyclic`, `s1_cyclic@six+guard+gate`.

    <base>[@scope][+guard][+gate]

base:  b0 (today's plans) | b1 (optimised fixed-time) | b2 (actuated) | s1_cyclic | s1_acyclic |
       s1_fair (s1_acyclic + waiting time, red cap and the b1 plan as a bias) |
       s3_select (s1_fair on the lights that a learned selection picked, b1 on the others) |
       any label of a trained policy (configs/strategies.yaml)
scope: network (default: every light) | corridor | six (the pilots; the rest keeps b0)
guard: spillback guard on the lights in scope; gate: perimeter gating of the core
"""

from __future__ import annotations

import gzip
import math
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from corridor_ai.common.config import ExperimentConfig
from corridor_ai.common.registry import Fixture, controlled_lights
from corridor_ai.control.actuated import Actuated, ActuatedParams
from corridor_ai.control.coordinated import (
    TimedPlan,
    TimedPlanController,
    coordinate,
    platoon_links,
    splits_for_cycle,
)
from corridor_ai.control.fixed_time import fixed_time_controller
from corridor_ai.control.gating import GateParams, PerimeterGate
from corridor_ai.control.max_pressure import MaxPressure, MaxPressureParams
from corridor_ai.control.spillback_guard import GuardParams, SpillbackGuard
from corridor_ai.control.topology import Topology

SPEC = re.compile(r"([a-z0-9_]+?)(?:@(six|corridor|network))?((?:\+(?:guard|gate))*)")
RULE_BASED = ("b0", "b1", "b2", "s1_cyclic", "s1_acyclic", "s1_fair", "s3_select")
NEEDS_PLANS = ("b1", "s1_fair", "s3_select")


@dataclass(frozen=True)
class StrategySpec:
    base: str
    scope: str = "network"
    guard: bool = False
    gate: bool = False

    @classmethod
    def parse(cls, text: str) -> StrategySpec:
        m = SPEC.fullmatch(text)
        if not m:
            raise ValueError(f"bad strategy '{text}'")
        extras = m.group(3)
        return cls(m.group(1), m.group(2) or "network", "+guard" in extras, "+gate" in extras)

    def __str__(self) -> str:
        scope = "" if self.scope == "network" else f"@{self.scope}"
        return f"{self.base}{scope}{'+guard' * self.guard}{'+gate' * self.gate}"


def route_flows(
    routes_file: Path, begin_s: float = 0.0, end_s: float = math.inf
) -> list[tuple[list[str], float]]:
    """(edges, mean veh/h between begin_s and end_s) per route of a scenario file: the demand a
    retiming study would use."""
    opener = gzip.open if routes_file.suffix == ".gz" else open
    with opener(routes_file, "rb") as fh:
        root = ET.parse(fh).getroot()
    named = {r.get("id"): r.get("edges").split() for r in root.iter("route") if r.get("id")}
    end_s = min(end_s, max(float(f.get("end")) for f in root.iter("flow")))
    out: dict[tuple[str, ...], float] = defaultdict(float)
    for f in root.iter("flow"):
        m = re.match(r"exp\(([0-9.eE+-]+)\)", f.get("period", ""))
        if not m:
            continue
        inner = f.find("route")
        edges = inner.get("edges").split() if inner is not None else named[f.get("route")]
        overlap = min(float(f.get("end")), end_s) - max(float(f.get("begin")), begin_s)
        if overlap > 0:
            out[tuple(edges)] += float(m.group(1)) * 3600 * overlap / (end_s - begin_s)
    return [(list(k), v) for k, v in out.items()]


def phase_ratios(net, routes, models, saturation: float = 1800.0) -> dict[str, list[float]]:
    """Flow ratio y of every phase of every light (largest lane flow it serves)."""
    lane: dict[str, float] = defaultdict(float)
    for edges, vph in routes:
        for a, b in zip(edges, edges[1:], strict=False):
            conns = [c for c in net.getEdge(a).getOutgoing().get(net.getEdge(b), [])
                     if c.getTLSID()]  # fmt: skip
            for c in conns:
                lane[c.getFromLane().getID()] += vph / len(conns)
    out = {}
    for tid, m in models.items():
        served = defaultdict(int)
        for lanes in m.lanes_by_phase:
            for ln in lanes:
                served[ln] += 1
        out[tid] = [max((lane.get(ln, 0.0) / saturation / served[ln] for ln in lanes), default=0.0)
                    for lanes in m.lanes_by_phase]  # fmt: skip
    return out


def worst_load(y: list[float], greens: tuple[int, ...], limits) -> float:
    """Highest v/c over the phases of a plan."""
    cycle = sum(greens) + len(greens) * (limits.yellow_s + limits.all_red_s)
    return max((r * cycle / g for r, g in zip(y, greens, strict=True)), default=0.0)


def own_cycle_plan(y: list[float], limits, longest_s: int = 120) -> TimedPlan:
    """The shortest cycle with the lowest worst load. With a green cap of 60 s a long common cycle
    hands the rest to an empty side street; a short one can be too short for three busy phases."""
    n = len(y)
    lost = n * (limits.yellow_s + limits.all_red_s)
    lo, hi = n * limits.min_green_s + lost, min(longest_s, n * limits.max_green_s + lost)
    plans = [splits_for_cycle(y, c, limits) for c in range(lo, max(lo, hi) + 1)]
    return TimedPlan(min(plans, key=lambda g: (round(worst_load(y, g, limits), 2), sum(g))))


def optimised_plans(
    net, routes, models, limits, cycle_s: int, own_cycle_above: float | None = None
) -> dict[str, TimedPlan]:
    """B1: common cycle, Webster splits, offsets on the main flows. A light runs half the cycle
    only while that leaves it under 60 % saturation (the lost time doubles). A light that the common
    cycle loads above `own_cycle_above` leaves the coordination and runs its own cycle."""
    y = phase_ratios(net, routes, models)
    plans = {}
    for tid, m in models.items():
        n = m.n_phases
        if n < 2:
            continue
        lost = n * (limits.yellow_s + limits.all_red_s)
        half = cycle_s // 2
        fits_half = half >= n * limits.min_green_s + lost and sum(y[tid]) < 0.6 * (1 - lost / half)
        c = half if cycle_s % 2 == 0 and fits_half else cycle_s
        c = min(c, n * limits.max_green_s + lost)
        plans[tid] = TimedPlan(splits_for_cycle(y[tid], c, limits))
    own = {}
    if own_cycle_above is not None:
        for tid, p in list(plans.items()):
            load = worst_load(y[tid], p.greens_s, limits)
            alone = own_cycle_plan(y[tid], limits)
            if load > own_cycle_above and worst_load(y[tid], alone.greens_s, limits) < load:
                own[tid] = alone
                del plans[tid]
    links = [ln for ln in platoon_links(net, routes, models) if ln.up in plans and ln.down in plans]
    return {**coordinate(plans, links, limits), **own}


def build_controllers(
    spec: StrategySpec,
    fixture: Fixture,
    cfg: ExperimentConfig,
    models,
    topology: Topology,
    params: dict[str, Any],
    plans: dict[str, TimedPlan] | None = None,
    policy=None,
) -> list:
    """Controllers for one run: the strategy on its lights and b0 on all others."""
    lights = tuple(controlled_lights(fixture, spec.scope).values())
    rest = tuple(t for t in models if t not in lights)
    if spec.base == "b0":
        main = fixed_time_controller(models, cfg.limits, lights)
    elif spec.base == "b1":
        if plans is None:
            raise ValueError("b1 needs its optimised plans")
        main = TimedPlanController({t: p for t, p in plans.items() if t in lights})
    elif spec.base == "b2":
        main = Actuated(models, topology, lights, ActuatedParams(**params.get("actuated", {})))
    elif spec.base in ("s1_cyclic", "s1_acyclic"):
        p = MaxPressureParams(cyclic=spec.base == "s1_cyclic", **params.get("max_pressure", {}))
        main = MaxPressure(models, topology, lights, p)
    elif spec.base in ("s1_fair", "s3_select"):
        if plans is None:
            raise ValueError(f"{spec.base} needs the optimised plans of b1")
        raw = {**params.get("max_pressure", {}), **params.get("fair", {})}
        if spec.base == "s3_select":  # as for the policies: the test seed picks the training seed
            trained = params["select"]
            raw["plan_lights"] = trained[params.get("seed", 0) % len(trained)]
        raw["plan_lights"] = tuple(raw.get("plan_lights", ()))
        main = MaxPressure(
            models, topology, lights, MaxPressureParams(**raw), TimedPlanController(plans)
        )
    elif policy is not None:
        main = policy
    else:
        raise ValueError(f"unknown strategy '{spec.base}'")
    if spec.guard:
        main = SpillbackGuard(main, topology, lights, GuardParams(**params.get("guard", {})))
    out = [main]
    if rest:
        out.append(fixed_time_controller(models, cfg.limits, rest))
    if spec.gate:
        g = params["gate"]
        gates = {t: frozenset(v) for t, v in g["gates"].items()}
        out = [PerimeterGate(_Joined(out), g["core_edges"], gates, GateParams(**g["pi"]))]
    return out


class _Joined:
    """Several controllers behind one interface (the gates may lie outside the scope)."""

    def __init__(self, parts: list) -> None:
        self.parts = parts
        self.tls_ids = tuple(t for p in parts for t in p.tls_ids)

    def reset(self, sim) -> None:
        for p in self.parts:
            p.reset(sim)

    def act(self, sim) -> dict[str, int | None]:
        req: dict[str, int | None] = {}
        for p in self.parts:
            req.update(p.act(sim))
        return req
