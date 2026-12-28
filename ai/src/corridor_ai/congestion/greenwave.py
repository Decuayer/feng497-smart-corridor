"""Emergency green wave on top of any strategy of the congestion study.

The study's runner adds it with ``params["green_wave"] = <variant>`` (GREEN_WAVE below, values
from strategies.yaml): the same ambulances and fire trucks on the KPI route in every variant, with
the same seeds. The PreemptionManager only asks for phases; the PhaseMachine keeps all limits.

``yield`` in a variant name: other drivers give way (SUMO bluelight device). That is a different
world, so it is only compared with ``none_yield``.

Ceiling: one run with 2 % of the traffic and every light green for the vehicle. No signal strategy
can make the trip faster than that, so ``1 - empty / without`` bounds the possible saving.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

from corridor_ai.common.config import ExperimentConfig
from corridor_ai.common.registry import Fixture
from corridor_ai.emergency.preemption import PreemptionManager
from corridor_ai.emergency.scenario import write_ev_routes
from corridor_ai.sim.metrics import tripinfo_records

CEILING_SCALE = 0.02


class GreenWave:
    """Controller wrapper: the strategy decides, the green wave overrides the lights it needs."""

    def __init__(self, parts: list, manager: PreemptionManager) -> None:
        self.parts, self.manager = parts, manager
        self.tls_ids = tuple(t for p in parts for t in p.tls_ids)

    def reset(self, sim) -> None:
        for p in self.parts:
            p.reset(sim)

    def act(self, sim) -> dict[str, int | None]:
        out: dict[str, int | None] = {}
        for p in self.parts:
            out.update(p.act(sim))
        out.update(self.manager.requests(sim))
        return out


def on_route(fixture: Fixture, net, variant: dict[str, Any]) -> Fixture:
    """`route: fastest`: the same trip (first to last edge of the KPI route) on the fastest streets
    instead of past all six pilots. Compare it only with a run without green wave on that route:
    a driver finds the short way without any signal control."""
    if variant.get("route", "corridor") == "corridor":
        return fixture
    edges = fixture.corridor_edges
    path, _ = net.getFastestPath(net.getEdge(edges[0]), net.getEdge(edges[-1]), vClass="emergency")
    routes = {**fixture.corridor_routes, "ev_fastest": tuple(e.getID() for e in path)}
    return dataclasses.replace(fixture, corridor_routes=routes, kpi_route="ev_fastest")


def configure(cfg: ExperimentConfig, variant: dict[str, Any]) -> ExperimentConfig:
    """`variant`: {preempt: bool}, `route` (see `on_route`) and any field of EmergencyConfig."""
    fields = {k: v for k, v in variant.items() if k not in ("preempt", "route")}
    em = dataclasses.replace(cfg.emergency, **{"preempt_lights": "corridor", **fields})
    return dataclasses.replace(cfg, emergency=em)


def ev_routes(fixture: Fixture, cfg: ExperimentConfig, seed: int) -> Path:
    return write_ev_routes(fixture, cfg, seed, int(cfg.sim.warmup_s + cfg.sim.horizon_s))


def ev_result(tripinfo: Path, cfg: ExperimentConfig, manager: PreemptionManager) -> dict[str, Any]:
    """Every emergency trip that entered: time on the way (entry delay included), arrived or not.
    Vehicles that never entered are the difference between `planned` and the trips listed."""
    trips = tripinfo_records(tripinfo, cfg.emergency.ev_vtypes)
    return {
        "trips": {t["id"]: {"time_s": round(float(t["duration_s"]) + float(t["depart_delay_s"]), 1),
                            "arrived": bool(t["arrived"])} for t in trips},
        "planned": cfg.emergency.ev_count,
        "activations": len(manager.activations),
        "hold_timeouts": sum(r.get("reason") == "hold_timeout" for r in manager.releases),
    }  # fmt: skip
