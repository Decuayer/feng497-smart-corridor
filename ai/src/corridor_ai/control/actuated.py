"""B2: vehicle-actuated control (gap-out), the usual step after fixed-time plans.

Phases keep their program order. A green is extended while vehicles keep arriving at the
detector (a vehicle within `zone_m` of the stop line and moving, or a gap shorter than
`max_gap_s`), up to the maximum green. Phases without any vehicle on their lanes are skipped.
Own implementation and not SUMO's `actuated` type, so that the PhaseMachine keeps the limits.
"""

from __future__ import annotations

from dataclasses import dataclass

from corridor_ai.control.topology import LaneCounts, Topology


@dataclass(frozen=True)
class ActuatedParams:
    zone_m: float = 35.0  # ASSUMPTION: loop about 2.5 s upstream of the stop line at 50 km/h
    max_gap_s: int = 3


class Actuated:
    def __init__(self, models, topology: Topology, tls_ids, params: ActuatedParams) -> None:
        self.models, self.topo, self.p = models, topology, params
        self.tls_ids = tuple(tls_ids)
        self.counts = LaneCounts(topology)
        self.last_seen: dict[str, float] = {}

    def reset(self, sim) -> None:  # noqa: ARG002 - interface
        self.counts, self.last_seen = LaneCounts(self.topo), {}

    def _occupied(self, sim, lane: str) -> bool:
        if not self.counts.vehicles(sim, (lane,)):
            return False
        length = self.topo.length[lane]
        for v in sim.api.lane.getLastStepVehicleIDs(lane):
            if length - float(sim.api.vehicle.getLanePosition(v)) <= self.p.zone_m:
                return True
        return False

    def act(self, sim) -> dict[str, int | None]:
        req: dict[str, int | None] = {}
        for tls in self.tls_ids:
            m = sim.machines[tls]
            if m.n_phases < 2 or m.current_green is None:
                continue
            served = {mv.in_lane for mv, _ in self.topo.lights[tls].by_phase[m.phase]}
            if any(self._occupied(sim, ln) for ln in served):
                self.last_seen[tls] = sim.time_s
            if not m.min_green_satisfied:
                continue
            gap = sim.time_s - self.last_seen.get(tls, -1e9)
            if gap < self.p.max_gap_s:
                req[tls] = None
                continue
            for step in range(1, m.n_phases):
                k = (m.phase + step) % m.n_phases
                lanes = {mv.in_lane for mv, _ in self.topo.lights[tls].by_phase[k]} - served
                if any(self.counts.approach(sim, ln)[0] for ln in lanes):
                    req[tls] = k
                    break
        return req
