"""What the running twin measures, for the dashboard (DRAFT `ai/metrics`, ADR 0011).

Reads the simulation every ``SAMPLE_S`` simulated seconds; nothing here influences a signal.
Definitions (the dashboard prints them next to the numbers):

* total delay: the time every vehicle has lost against free driving (SUMO's `timeLoss`) plus the
  time vehicles wait outside a full entry. The evaluation's KPI also counts the dwell time of buses
  at their stops (the same in every strategy); this live value does not.
* control delay of an approach: vehicles x (1 - speed / limit) on the last 120 m before the stop
  line, divided by the vehicles that left this stretch, over the last 5 min. LOS after HCM 6.
* spillback: a movement has green and waiting vehicles, but the lane behind the light is full.
* MFD production: vehicles x speed, mean of the last minute, in vehicle-km per hour.
"""

from __future__ import annotations

import sys
import time
from collections import defaultdict, deque
from typing import Any

from corridor_ai.congestion.kpi import los
from corridor_ai.control.topology import LaneCounts, Topology

SAMPLE_S = 5
WINDOW = 300 // SAMPLE_S  # samples in 5 min
MINUTE = 60 // SAMPLE_S
JAM = 0.85
MAX_RED_S = 120
MIN_BOTTLENECK = 5  # vehicles
ARTERIAL = ("trunk", "primary", "secondary", "tertiary")
MIX = {"passenger": "car", "motorcycle": "motorcycle", "delivery": "light_commercial",
       "truck": "truck", "bus": "bus", "emergency": "emergency"}  # fmt: skip


def arterial_edges(net) -> list[str]:
    """Street sections drawn on the speed map, in the order of `link_speeds` indices."""
    return sorted(
        e.getID() for e in net.getEdges()
        if e.getType().removeprefix("highway.").removesuffix("_link") in ARTERIAL
    )  # fmt: skip


def memory_mb() -> float | None:
    """Resident memory now (Linux), else the peak (macOS), else null."""
    try:
        with open("/proc/self/status", encoding="ascii") as fh:
            return next(round(int(x.split()[1]) / 1024, 1) for x in fh if x.startswith("VmRSS:"))
    except (OSError, StopIteration):
        pass
    try:
        import resource
    except ImportError:  # Windows
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


class Totals:
    """Network totals since `restart`: the part the shadow baseline measures too."""

    def __init__(self, sim) -> None:
        api = sim.api
        self.limit = {e: float(api.lane.getMaxSpeed(f"{e}_0")) for e in api.edge.getIDList()}
        self.restart(sim)

    def restart(self, sim) -> None:
        self.since = sim.time_s
        self.delay_s = self.co2_mg = 0.0
        self.production: deque[float] = deque(maxlen=MINUTE)  # veh m/s
        self.arrived: deque[tuple[float, int]] = deque(maxlen=WINDOW + 1)
        self.arrived.append((sim.time_s, sim.arrived))
        self.edges: dict[str, tuple[int, float]] = {}  # edge -> vehicles, speed
        vehicle = sim.api.vehicle
        self._lost = {v: vehicle.getTimeLoss(v) for v in vehicle.getIDList()}
        # The first report may come before the first sample: start with the state now, not at zero.
        dist = sum(max(vehicle.getSpeed(v), 0.0) for v in self._lost)
        self.vehicles, self.waiting = len(self._lost), len(sim.api.simulation.getPendingVehicles())
        self.speed_kmh = 3.6 * dist / max(self.vehicles, 1)
        self.production.append(dist)

    def takeover(self, sim) -> None:
        """Another strategy takes over: delay and CO2 count from now. The sliding windows go on."""
        vehicle = sim.api.vehicle
        self.since = sim.time_s
        self.delay_s = self.co2_mg = 0.0
        self._lost = {v: vehicle.getTimeLoss(v) for v in vehicle.getIDList()}

    def sample(self, sim) -> None:
        edge, vehicle = sim.api.edge, sim.api.vehicle
        lost, loss, dist, co2 = {}, 0.0, 0.0, 0.0
        for v in vehicle.getIDList():
            lost[v] = vehicle.getTimeLoss(v)
            loss += lost[v] - self._lost.get(v, 0.0)
            dist += max(vehicle.getSpeed(v), 0.0)
            co2 += vehicle.getCO2Emission(v)
        self._lost, n_all = lost, len(lost)
        self.edges = {}
        for e in self.limit:
            n = edge.getLastStepVehicleNumber(e)
            if not n:
                continue
            self.edges[e] = (n, max(edge.getLastStepMeanSpeed(e), 0.0))
        self.waiting = len(sim.api.simulation.getPendingVehicles())
        self.vehicles = n_all
        self.delay_s += loss + SAMPLE_S * self.waiting
        self.co2_mg += SAMPLE_S * co2
        self.speed_kmh = 3.6 * dist / n_all if n_all else 0.0
        self.production.append(dist)
        self.arrived.append((sim.time_s, sim.arrived))

    def payload(self) -> dict[str, Any]:
        (t0, a0), (t1, a1) = self.arrived[0], self.arrived[-1]
        return {
            "vehicles": self.vehicles,
            "waiting_outside": self.waiting,
            "throughput_veh_h": round(3600 * (a1 - a0) / (t1 - t0), 1) if t1 > t0 else 0.0,
            "total_delay_veh_h": round(self.delay_s / 3600, 2),
            "co2_kg": round(self.co2_mg / 1e6, 2),
            "mean_speed_kmh": round(self.speed_kmh, 2),
        }

    def production_veh_km_h(self) -> float:
        return round(3.6 * sum(self.production) / max(len(self.production), 1), 1)


class _Approach:
    """Lanes of one approach (the stop-line edge and up to 120 m upstream)."""

    def __init__(self, light: str, edge: str, street: str, lanes: list[str]) -> None:
        self.light, self.edge, self.street, self.lanes = light, edge, street, lanes
        self.loss: deque[float] = deque(maxlen=WINDOW)
        self.left: deque[int] = deque(maxlen=WINDOW)
        self.queues: deque[int] = deque(maxlen=2 * MINUTE)
        self.inside: set[str] = set()
        self.spill: deque[bool] = deque(maxlen=MINUTE)

    def sample(self, api, limit: dict[str, float], blocked: bool) -> None:
        ids: set[str] = set()
        loss, queue = 0.0, 0
        for ln in self.lanes:
            here = api.lane.getLastStepVehicleIDs(ln)
            if not here:
                continue
            ids.update(here)
            v = api.lane.getLastStepMeanSpeed(ln)
            loss += len(here) * max(1 - v / limit[ln.rsplit("_", 1)[0]], 0.0)
            queue += api.lane.getLastStepHaltingNumber(ln)
        self.loss.append(SAMPLE_S * loss)
        self.left.append(len(self.inside - ids))
        self.inside = ids
        self.queues.append(queue)
        self.spill.append(blocked)

    @property
    def vehicles(self) -> int:
        """Vehicles that left; when nobody could, those that stand there."""
        return sum(self.left) or len(self.inside)

    @property
    def delay_s(self) -> float | None:
        return sum(self.loss) / self.vehicles if self.vehicles else None

    @property
    def queue(self) -> int:
        return self.queues[-1] if self.queues else 0


class LiveMetrics:
    """Second hook of the bridge's CorridorSim (after the warm-up)."""

    def __init__(self, sim, net, topology: Topology, pilots: set[str], names: dict[str, str],
                 routes: dict[str, dict[str, Any]], critical: float | None) -> None:  # fmt: skip
        """`names`: SUMO light id -> registry id. `routes`: id -> {label, edges}."""
        self.topo, self.names, self.pilots = topology, names, pilots
        self.critical, self.routes = critical, routes
        self.totals = Totals(sim)
        self.counts = LaneCounts(topology)
        self.length = {e.getID(): e.getLength() for e in net.getEdges()}
        self.street = {e.getID(): e.getName() or "(unnamed)" for e in net.getEdges()}
        self.map_index = {e: i for i, e in enumerate(arterial_edges(net))}
        self.approaches: dict[str, list[_Approach]] = {}
        self.position: dict[str, tuple[float, float]] = {}
        for tls, light in topology.lights.items():
            zones: dict[str, list[str]] = defaultdict(list)
            for mv in light.movements:
                zone = zones[mv.in_lane.rsplit("_", 1)[0]]
                zone += [ln for ln in topology.approach[mv.in_lane] if ln not in zone]
            self.approaches[tls] = [_Approach(tls, e, self._name(e, z), z)
                                    for e, z in zones.items()]  # fmt: skip
            pts = [net.getEdge(e).getShape()[-1] for e in zones]
            self.position[tls] = sim.api.simulation.convertGeo(
                sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            )
        self.edge_history: dict[str, deque] = {
            e: deque(maxlen=MINUTE) for r in routes.values() for e in r["edges"]
        }
        self.blocked: set[str] = set()
        self.teleports: deque[int] = deque([sim.teleports], maxlen=MINUTE + 1)
        self._mix_of: dict[str, str] = {}
        self.mix: dict[str, int] = dict.fromkeys(MIX.values(), 0)
        self.actions = None  # SimActions, for the incident
        self._step, self._decide = deque(maxlen=10), deque(maxlen=10)
        self._seconds: deque[float] = deque(maxlen=200)
        self._clock = time.monotonic
        self._cpu = (self._clock(), time.process_time())
        self.metrics_ms = 0.0

    def _name(self, edge: str, zone: list[str]) -> str:
        """The street of the stop-line section, or of the nearest named one upstream."""
        if self.street[edge] != "(unnamed)":
            return self.street[edge]
        named = (self.street[ln.rsplit("_", 1)[0]] for ln in zone)
        return next((s for s in named if s != "(unnamed)"), "(unnamed)")

    # ---- every simulated second ------------------------------------------------------------
    def timed(self, sumo_s: float, decision_s: float) -> None:
        self._step.append(sumo_s)
        self._decide.append(decision_s)
        self._seconds.append(self._clock())

    def __call__(self, sim) -> None:
        if int(sim.time_s) % SAMPLE_S:
            return
        began = time.perf_counter()
        self.totals.sample(sim)
        self.teleports.append(sim.teleports)
        for e, h in self.edge_history.items():
            h.append(self.totals.edges.get(e, (0, 0.0)))
        blocked_lanes = self._spillback(sim)
        for tls, rows in self.approaches.items():
            for a in rows:
                a.sample(sim.api, self.totals.limit, not blocked_lanes[tls].isdisjoint(a.lanes))
        self.blocked = {t for t, lanes in blocked_lanes.items() if lanes}
        self._vehicle_mix(sim.api)
        self.metrics_ms = 1000 * (time.perf_counter() - began)

    def _spillback(self, sim) -> dict[str, set[str]]:
        """Light -> incoming lanes with green and waiting vehicles that cannot leave."""
        out: dict[str, set[str]] = {t: set() for t in self.approaches}
        for tls, light in self.topo.lights.items():
            m = sim.machines[tls]
            if m.current_green is None:
                continue
            for mv, _ in light.by_phase[m.phase]:
                if self.counts.halting(sim, (mv.in_lane,)) and self.counts.exit_blocked(
                    sim, mv.out_lane, JAM
                ):
                    out[tls].add(mv.in_lane)
        return out

    def _vehicle_mix(self, api) -> None:
        mix, seen = dict.fromkeys(MIX.values(), 0), {}
        for v in api.vehicle.getIDList():
            kind = self._mix_of.get(v)
            if kind is None:
                kind = MIX.get(api.vehicle.getVehicleClass(v), "car")
            seen[v] = kind
            mix[kind] += 1
        self._mix_of, self.mix = seen, mix

    # ---- message ---------------------------------------------------------------------------
    def route_time(self, edges: list[str]) -> float:
        """Seconds at the mean speeds of the last minute (at the limit where nobody drove)."""
        total = 0.0
        for e in edges:
            limit, rows = self.totals.limit[e], self.edge_history[e]
            n, nv = sum(r[0] for r in rows), sum(r[0] * r[1] for r in rows)
            total += self.length[e] / max(min(nv / n, limit) if n else limit, 0.5)
        return total

    def _cause(self, sim, a: _Approach) -> str | None:
        if any(a.spill):
            return "spillback"
        m = sim.machines[a.light]
        for k, phase in enumerate(self.topo.lights[a.light].by_phase):
            if m.time_since_served[k] > MAX_RED_S and any(mv.in_lane in a.lanes for mv, _ in phase):
                return "starvation"
        if len(a.queues) == a.queues.maxlen and min(a.queues) > 0:
            return "oversaturated"  # the queue did not clear for 2 min
        return None

    def payload(self, sim, shadow: dict[str, Any] | None) -> dict[str, Any]:
        tot, name = self.totals, lambda t: self.names.get(t, t)
        lights = []
        for tls, rows in self.approaches.items():
            n = sum(a.vehicles for a in rows)
            d = sum(sum(a.loss) for a in rows) / n if n else None
            x, y = self.position[tls]
            lights.append({
                "id": name(tls), "delay_s": None if d is None else round(d, 1),
                "los": None if d is None else los(d), "queue_veh": sum(a.queue for a in rows),
                "spillback": tls in self.blocked, "x": round(x, 6), "y": round(y, 6),
            })  # fmt: skip
        approaches = [
            {"intersection_id": name(tls), "street": a.street, "link_id": a.edge,
             "delay_s": None if a.delay_s is None else round(a.delay_s, 1),
             "los": None if a.delay_s is None else los(a.delay_s), "queue_veh": a.queue}
            for tls in self.approaches if tls in self.pilots for a in self.approaches[tls]
        ]  # fmt: skip
        ranked = sorted((a for rows in self.approaches.values() for a in rows),
                        key=lambda a: -a.queue)  # fmt: skip
        worst = []
        for a in ranked:
            if a.queue < MIN_BOTTLENECK or len(worst) == 8:
                break
            if cause := self._cause(sim, a):
                worst.append({"light_id": name(a.light), "street": a.street,
                              "queue_veh": a.queue, "cause": cause})  # fmt: skip
        now, cpu = self._clock(), time.process_time()
        (t0, c0), self._cpu = self._cpu, (now, cpu)
        recent = [t for t in self._seconds if now - t <= 10.0]
        speed = (len(recent) - 1) / (recent[-1] - recent[0]) if len(recent) > 2 else 0.0
        mean = lambda q: round(1000 * sum(q) / len(q), 2) if q else 0.0  # noqa: E731
        mapped = {self.map_index[e]: round(100 * v / tot.limit[e])
                  for e, (_, v) in tot.edges.items() if e in self.map_index}  # fmt: skip
        inc = self.actions.incident if self.actions else None
        return {
            "network": {
                **tot.payload(), "production_veh_km_h": tot.production_veh_km_h(),
                "critical_vehicles": self.critical, "spillback_lights": len(self.blocked),
                "elapsed_s": round(sim.time_s - tot.since, 1),
            },
            "lights": lights,
            "approaches": approaches,
            "routes": [
                {"id": k, "label": r["label"], "travel_time_s": round(self.route_time(r["edges"])),
                 "free_flow_s": round(sum(self.length[e] / tot.limit[e] for e in r["edges"]))}
                for k, r in self.routes.items()
            ],
            "bottlenecks": worst,
            "alerts": self._alerts(inc, name),
            "incident": inc and {"link_id": inc.link_id, "lane": inc.lane, "street": inc.street,
                                 "remaining_s": round(inc.remaining_s(sim.time_s), 1)},
            "vehicle_mix": self.mix,
            "link_speeds": [[i, min(p, 150)] for i, p in sorted(mapped.items())],
            "performance": {
                "sim_step_ms": mean(self._step), "real_time_factor": round(speed, 2),
                "decision_ms": mean(self._decide), "decision_lights": len(self.approaches),
                "metrics_ms": round(self.metrics_ms, 2),
                "cpu_pct": round(100 * (cpu - c0) / (now - t0), 1) if now > t0 else None,
                "memory_mb": memory_mb(),
            },
            "shadow": shadow,
        }  # fmt: skip

    def _alerts(self, inc, name) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        n = self.totals.vehicles
        if self.critical and n > self.critical:
            out.append({"kind": "gridlock_risk", "message":
                        f"{n} vehicles in the network, above the critical {self.critical:g}: "
                        "more vehicles now mean less traffic gets through."})  # fmt: skip
        if inc:
            out.append({"kind": "incident", "message":
                        f"Lane {inc.lane + 1} of {inc.street} is blocked."})  # fmt: skip
        if (new := self.teleports[-1] - self.teleports[0]) > 0:
            out.append({"kind": "teleport", "message":
                        f"{new} stuck vehicle(s) were moved by the simulator in the last minute "
                        "(a sign of a jam that would not clear)."})  # fmt: skip
        out += [{"kind": "spillback", "light_id": name(t), "message":
                 "Green, but the street behind the light is full."}
                for t in sorted(self.blocked)]  # fmt: skip
        return out[:10]
