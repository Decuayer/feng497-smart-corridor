"""What an operator may change in the running simulation: demand, an incident, an emergency
vehicle. The live run and its shadow baseline get the same actions in the same second, so both
see the same traffic. Nothing here touches a signal.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from corridor_ai.bridge.world import SUMO_TYPE
from corridor_ai.common.config import ExperimentConfig
from corridor_ai.common.paths import CACHE_DIR
from corridor_ai.common.registry import Fixture

MIN_LINK_M = 20.0


def ev_types_file(fixture: Fixture, cfg: ExperimentConfig) -> Path:
    """Vehicle types of ambulance and fire truck, and one route per corridor direction."""
    sf = cfg.emergency.ev_speed_factor
    path = CACHE_DIR / "ev_routes" / fixture.name / f"live_sf{sf:g}.rou.xml"
    lines = ["<routes>"]
    for vid, color in (("emergency", "1,1,1"), ("firebrigade", "1,0,0")):
        lines.append(f'  <vType id="{vid}" vClass="emergency" guiShape="{vid}" '
                     f'speedFactor="{sf}" speedDev="0" color="{color}"/>')  # fmt: skip
    for name, edges in fixture.corridor_routes.items():
        lines.append(f'  <route id="ev_{name}" edges="{" ".join(edges)}"/>')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([*lines, "</routes>"]) + "\n", "utf-8")
    return path


@dataclass
class Incident:
    vehicle: str
    link_id: str
    lane: int
    duration_s: int
    street: str
    stopped_at: float | None = None  # the vehicle may first wait for a gap

    def remaining_s(self, now: float) -> float:
        if self.stopped_at is None:
            return float(self.duration_s)
        return max(self.stopped_at + self.duration_s - now, 0.0)


class SimActions:
    """Applies actions ``(name, kwargs)`` to one SUMO run."""

    def __init__(self, sim) -> None:
        self.sim = sim
        self.incident: Incident | None = None

    def apply(self, name: str, kw: dict[str, Any]) -> None:
        getattr(self, f"do_{name}")(**kw)

    def do_demand(self, pct: int) -> None:
        """For vehicles that enter from now on. SUMO scales every flow of the scenario."""
        self.sim.api.simulation.setScale(pct / 100)

    def do_emergency(self, vehicle: str, kind: str, route: str) -> None:
        """SUMO inserts it as soon as there is room."""
        self.sim.api.vehicle.add(vehicle, f"ev_{route}", typeID=SUMO_TYPE[kind],
                                 departLane="best", departSpeed="max")  # fmt: skip

    def check_incident(self, link_id: str, lane: int) -> str:
        """Raises ValueError when no vehicle can stand there. Returns the street name."""
        api = self.sim.api
        if link_id.startswith(":") or link_id not in api.edge.getIDList():
            raise ValueError(f"no street section {link_id}")
        if not 0 <= lane < api.edge.getLaneNumber(link_id):
            raise ValueError(f"{link_id} has {api.edge.getLaneNumber(link_id)} lanes")
        allowed = api.lane.getAllowed(f"{link_id}_{lane}")
        if allowed and "passenger" not in allowed:
            raise ValueError(f"lane {lane} of {link_id} is not open to cars")
        if api.lane.getLength(f"{link_id}_{lane}") < MIN_LINK_M:
            raise ValueError(f"{link_id} is too short for an incident")
        return api.edge.getStreetName(link_id) or link_id

    def do_incident(self, vehicle: str, link_id: str, lane: int, duration_s: int) -> None:
        """A broken-down car blocks one lane and drives on when the time is over."""
        street, api = self.check_incident(link_id, lane), self.sim.api
        self.do_clear_incident()
        pos = 0.6 * api.lane.getLength(f"{link_id}_{lane}")
        api.route.add(f"r_{vehicle}", [link_id])
        api.vehicle.add(vehicle, f"r_{vehicle}", departLane=str(lane),
                        departPos=f"{pos:.1f}", departSpeed="0")  # fmt: skip
        api.vehicle.setStop(vehicle, link_id, pos=pos + 0.5, laneIndex=lane, duration=duration_s)
        api.vehicle.setColor(vehicle, (255, 60, 0, 255))
        self.incident = Incident(vehicle, link_id, lane, duration_s, street)

    def do_clear_incident(self) -> None:
        if self.incident is None:
            return
        if self.incident.vehicle in self.sim.api.vehicle.getLoadedIDList() or (
            self.incident.vehicle in self.sim.api.vehicle.getIDList()
        ):
            self.sim.api.vehicle.remove(self.incident.vehicle)
        self.incident = None

    def after_step(self) -> None:
        """Follow the incident: it starts when the car stands and ends by itself."""
        inc = self.incident
        if inc is None:
            return
        if inc.stopped_at is None:
            if inc.vehicle in self.sim.api.vehicle.getIDList() and (
                self.sim.api.vehicle.isStopped(inc.vehicle)
            ):
                inc.stopped_at = self.sim.time_s
        elif inc.remaining_s(self.sim.time_s) <= 0:
            self.incident = None
