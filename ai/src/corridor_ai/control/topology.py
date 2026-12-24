"""Lane topology around the traffic lights: what feeds a link and what it feeds.

Joined junctions leave short lanes at the stop line and behind the light, so a single lane says
little about the queue. Every lane is therefore extended over the neighbouring lanes without a
light in between, up to `reach_m` (approach: upstream; exit: downstream).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

VEHICLE_M = 7.5  # length + gap of a standing car


@dataclass(frozen=True)
class Movement:
    link: int
    in_lane: str
    out_lane: str


@dataclass(frozen=True)
class LightTopology:
    tls_id: str
    movements: tuple[Movement, ...]
    by_phase: tuple[tuple[tuple[Movement, float], ...], ...]  # (movement, 1.0 for G, 0.5 for g)


@dataclass(frozen=True)
class Topology:
    lights: dict[str, LightTopology]
    approach: dict[str, tuple[str, ...]]  # incoming lane -> itself + upstream lanes
    exit_zone: dict[str, tuple[str, ...]]  # outgoing lane -> itself + downstream lanes
    length: dict[str, float]

    def capacity(self, lanes: tuple[str, ...]) -> float:
        """Vehicles that fit on these lanes when they stand still."""
        return max(sum(self.length[ln] for ln in lanes) / VEHICLE_M, 1.0)


def _extend(lane, neighbours, reach_m: float, length: dict[str, float]) -> tuple[str, ...]:
    out, frontier, total = [lane], [lane], lane.getLength()
    while frontier and total < reach_m:
        nxt = []
        for ln in frontier:
            for other in neighbours(ln):
                if other not in out:
                    out.append(other)
                    nxt.append(other)
        if nxt:
            total += max(ln.getLength() for ln in nxt)
        frontier = nxt
    for ln in out:
        length[ln.getID()] = ln.getLength()
    return tuple(ln.getID() for ln in out)


def build_topology(net, models, reach_m: float = 120.0) -> Topology:
    incoming: dict = {}
    for e in net.getEdges():
        for ln in e.getLanes():
            for c in ln.getOutgoing():
                incoming.setdefault(c.getToLane(), []).append(c)

    def upstream(ln):
        return [c.getFromLane() for c in incoming.get(ln, []) if not c.getTLSID()]

    def downstream(ln):
        free = [c for c in ln.getOutgoing() if not c.getTLSID()]
        straight = [c for c in free if c.getDirection() == "s"]
        return [c.getToLane() for c in (straight or free[:1])]

    lights, approach, exits, length = {}, {}, {}, {}
    for tls in net.getTrafficLights():
        tid = tls.getID()
        moves = []
        for a, b, i in tls.getConnections():
            moves.append(Movement(i, a.getID(), b.getID()))
            if a.getID() not in approach:
                approach[a.getID()] = _extend(a, upstream, reach_m, length)
            if b.getID() not in exits:
                exits[b.getID()] = _extend(b, downstream, reach_m, length)
        moves.sort(key=lambda m: (m.link, m.in_lane, m.out_lane))
        phases = tuple(
            tuple((m, 1.0 if s[m.link] == "G" else 0.5) for m in moves if s[m.link] in "Gg")
            for s in models[tid].green_states
        )
        lights[tid] = LightTopology(tid, tuple(moves), phases)
    return Topology(lights, approach, exits, length)


@lru_cache(maxsize=8)
def load_topology(net_file: str | Path, reach_m: float = 120.0) -> Topology:
    import sumolib

    from corridor_ai.sim.tls_model import load_tls_models

    net = sumolib.net.readNet(str(net_file), withPrograms=True)
    return build_topology(net, load_tls_models(net_file), reach_m)


class LaneCounts:
    """Vehicle and queue counts per lane, read once per simulated second on demand."""

    def __init__(self, topology: Topology) -> None:
        self.topo = topology
        self.faults = getattr(topology, "faults", None)  # robustness runs (congestion/faults.py)
        self._t = -1.0
        self._n: dict[str, int] = {}
        self._h: dict[str, int] = {}
        self._w: dict[str, float] = {}

    def _fresh(self, sim) -> None:
        if sim.time_s != self._t:
            self._t = sim.time_s
            self._n.clear()
            self._h.clear()
            self._w.clear()

    def _read(self, lane: str, true: int) -> int:
        return int(true) if self.faults is None else self.faults.read(lane, int(true))

    def vehicles(self, sim, lanes: tuple[str, ...]) -> int:
        self._fresh(sim)
        for ln in lanes:
            if ln not in self._n:
                self._n[ln] = self._read(ln, sim.api.lane.getLastStepVehicleNumber(ln))
        return sum(self._n[ln] for ln in lanes)

    def halting(self, sim, lanes: tuple[str, ...]) -> int:
        self._fresh(sim)
        for ln in lanes:
            if ln not in self._h:
                self._h[ln] = self._read(ln, sim.api.lane.getLastStepHaltingNumber(ln))
        return sum(self._h[ln] for ln in lanes)

    def standing_s(self, sim, in_lane: str) -> float:
        """Seconds that the vehicles on an approach have been standing, summed. A faulty or
        missing detector reports nothing, so the term is lost with it."""
        self._fresh(sim)
        lanes = self.topo.approach[in_lane]
        for ln in lanes:
            if ln not in self._w:
                seen = self.faults is None or self.vehicles(sim, (ln,)) > 0
                self._w[ln] = float(sim.api.lane.getWaitingTime(ln)) if seen else 0.0
        return sum(self._w[ln] for ln in lanes)

    def approach(self, sim, in_lane: str) -> tuple[int, float]:
        """(vehicles, share of storage in use) on the approach of an incoming lane."""
        lanes = self.topo.approach[in_lane]
        n = self.vehicles(sim, lanes)
        return n, min(n / self.topo.capacity(lanes), 1.0)

    def exit(self, sim, out_lane: str) -> tuple[int, float]:
        lanes = self.topo.exit_zone[out_lane]
        n = self.vehicles(sim, lanes)
        return n, min(n / self.topo.capacity(lanes), 1.0)

    def exit_blocked(self, sim, out_lane: str, jam: float) -> bool:
        """The exit cannot take another vehicle: its first lane is full of standing vehicles
        (or the whole exit zone is, when the first lane is too short to judge)."""
        first = (out_lane,)
        lanes = first if self.topo.length[out_lane] >= 4 * VEHICLE_M else (
            self.topo.exit_zone[out_lane])  # fmt: skip
        return self.halting(sim, lanes) >= jam * self.topo.capacity(lanes)
