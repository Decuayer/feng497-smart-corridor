"""KPIs for congested runs.

Mean travel time of finished trips misleads under congestion: only lucky vehicles finish. The
primary KPI is the **total delay after the warm-up**: the time every vehicle lost against free
driving (SUMO `timeLoss` per vehicle, unfinished trips included) plus the time vehicles spend
waiting outside a full entry (the pending queue, integrated every second). Vehicles that never
enter count in full. The edge output would be about 5 % higher: it counts a vehicle that stands
across two sections in both, and the dwell time of buses at their stops.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from corridor_ai.control.topology import LaneCounts, Topology

EDGE_PERIOD_S = 300
# HCM 6th ed., signalised intersections: control delay (s/veh) upper bounds
LOS_LIMITS = (("A", 10.0), ("B", 20.0), ("C", 35.0), ("D", 55.0), ("E", 80.0))


def los(delay_s: float) -> str:
    if math.isnan(delay_s):
        return "-"
    return next((g for g, lim in LOS_LIMITS if delay_s <= lim), "F")


def edgedata_additional(path: Path, out: Path) -> Path:
    path.write_text(
        f'<additional><edgeData id="kpi" file="{out}" period="{EDGE_PERIOD_S}" '
        'withInternal="true"/></additional>\n',
        "utf-8",
    )
    return path


@dataclass
class KpiCollector:
    """Second hook of CorridorSim: counts that SUMO does not write to a file."""

    topology: Topology
    warmup_s: int
    jam: float = 0.85
    sample_s: int = 5
    pending_veh_s: float = 0.0
    spillback_events: int = 0
    spillback_s: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    max_queue: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    max_red_s: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    mfd: list[tuple[int, int, int, int]] = field(default_factory=list)
    _blocked: set = field(default_factory=set)
    _arrived0: int = 0
    arrived_at_warmup: int | None = None
    loss_at_warmup_s: float = 0.0  # already lost by the vehicles that were driving then

    def __post_init__(self) -> None:
        self.counts = LaneCounts(self.topology)

    def __call__(self, sim) -> None:
        t = int(sim.time_s)
        if t < self.warmup_s:
            return
        if self.arrived_at_warmup is None:
            self.arrived_at_warmup = self._arrived0 = sim.arrived
            vehicle = sim.api.vehicle
            self.loss_at_warmup_s = sum(vehicle.getTimeLoss(v) for v in vehicle.getIDList())
        pending = len(sim.api.simulation.getPendingVehicles())
        self.pending_veh_s += pending
        if t % 60 == 0:
            self.mfd.append((t, int(sim.api.vehicle.getIDCount()), sim.arrived - self._arrived0,
                             pending))  # fmt: skip
            self._arrived0 = sim.arrived
        if t % self.sample_s == 0:
            self._lights(sim)

    def _lights(self, sim) -> None:
        now = set()
        for tls, light in self.topology.lights.items():
            m = sim.machines.get(tls)
            if m is None:
                continue
            for ln in {mv.in_lane for mv in light.movements}:
                q = self.counts.halting(sim, self.topology.approach[ln])
                self.max_queue[ln] = max(self.max_queue[ln], q)
            if m.n_phases > 1:
                self.max_red_s[tls] = max(self.max_red_s[tls], *m.time_since_served)
            if m.current_green is None:
                continue
            for mv, _ in light.by_phase[m.phase]:
                if self.counts.halting(sim, (mv.in_lane,)) and self.counts.exit_blocked(
                    sim, mv.out_lane, self.jam
                ):
                    now.add((tls, mv.out_lane))
        for tls, _ in now:
            self.spillback_s[tls] += self.sample_s
        self.spillback_events += len(now - self._blocked)  # a new exit lane full at green
        self._blocked = now


# ------------------------------------------------------------------ edgeData
Interval = dict[str, dict[str, float]]


def read_edgedata(path: Path, begin_s: float) -> list[tuple[float, Interval]]:
    """[(interval begin, {edge: values})] from `begin_s` on."""
    keep = ("timeLoss", "traveltime", "left", "arrived", "sampledSeconds", "speed", "occupancy",
            "entered", "departed")  # fmt: skip
    out: list[tuple[float, Interval]] = []
    for _, iv in ET.iterparse(str(path), events=("end",)):
        if iv.tag != "interval":
            continue
        if float(iv.get("begin")) >= begin_s:
            out.append((float(iv.get("begin")), {
                e.get("id"): {k: float(e.get(k)) for k in keep if e.get(k) is not None}
                for e in iv.iter("edge")
            }))  # fmt: skip
        iv.clear()
    return out


def time_lost_after(tripinfo: Path, warmup_s: float, loss_at_warmup_s: float) -> float:
    """Vehicle-seconds lost after the warm-up. Needs `--tripinfo-output.write-unfinished`."""
    total = -loss_at_warmup_s
    for _, el in ET.iterparse(str(tripinfo), events=("end",)):
        if el.tag == "tripinfo":
            arrival = float(el.get("arrival"))
            if arrival < 0 or arrival > warmup_s:  # < 0: still driving at the end
                total += float(el.get("timeLoss"))
            el.clear()
    return total


def network_totals(ivs: list[tuple[float, Interval]]) -> dict[str, float]:
    loss = dist = secs = 0.0
    for _, edges in ivs:
        for v in edges.values():
            loss += v.get("timeLoss", 0.0)
            s = v.get("sampledSeconds", 0.0)
            secs += s
            dist += s * v.get("speed", 0.0)
    return {"time_loss_veh_s": loss, "vehicle_seconds": secs, "vehicle_m": dist,
            "mean_speed_kmh": 3.6 * dist / secs if secs else 0.0}  # fmt: skip


def approach_delay(
    ivs: list[tuple[float, Interval]], approaches: dict[str, list[str]]
) -> dict[str, dict[str, float]]:
    """Control delay per vehicle of every approach (edges of the approach zone)."""
    out = {}
    for name, edges in approaches.items():
        loss = sum(iv.get(e, {}).get("timeLoss", 0.0) for _, iv in ivs for e in edges)
        n = sum(iv.get(edges[0], {}).get("left", 0.0) for _, iv in ivs)
        out[name] = {"delay_s": loss / n if n else math.nan, "vehicles": n}
    return out


def walk_route(
    ivs: list[tuple[float, Interval]], edges: list[str], free_s: dict[str, float], every_s: int = 60
) -> list[float]:
    """Travel times (s) of virtual probes that start every minute and use the edge travel times
    of the interval in which they reach each edge. Probes that leave the data are dropped."""
    if not ivs:
        return []
    first, last = ivs[0][0], ivs[-1][0] + EDGE_PERIOD_S
    out = []
    t0 = first
    while t0 < last:
        t = t0
        for e in edges:
            if t >= last:
                break
            iv = ivs[int((t - first) // EDGE_PERIOD_S)][1]
            t += max(iv.get(e, {}).get("traveltime", free_s[e]), free_s[e])
        else:
            if t <= last:
                out.append(t - t0)
        t0 += every_s
    return out


def percentile(xs: list[float], q: float) -> float:
    if not xs:
        return math.nan
    s = sorted(xs)
    k = (len(s) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def frozen_rings(
    ivs: list[tuple[float, Interval]], successors: dict[str, list[str]], occupancy: float = 40.0
) -> list[dict[str, Any]]:
    """Deadlocks: rings of neighbouring edges that are full and let nobody out for a whole
    interval. Heavy but moving congestion has outflow and is not reported."""
    import networkx as nx

    found = []
    for begin, iv in ivs:
        stuck = {
            e for e, v in iv.items()
            if not e.startswith(":") and v.get("occupancy", 0.0) >= occupancy
            and v.get("left", 0.0) + v.get("arrived", 0.0) == 0
        }  # fmt: skip
        g = nx.DiGraph((a, b) for a in stuck for b in successors.get(a, []) if b in stuck)
        for ring in nx.strongly_connected_components(g):
            if len(ring) > 1:
                found.append({"begin_s": begin, "edges": sorted(ring)})
    return found


def recovery_time(
    mfd: list[tuple[int, int, int, int]], critical: float, peak_end_s: int
) -> float | None:
    """Seconds after the peak until the accumulation stays at or under the critical value."""
    if not critical:
        return None
    over = [t for t, n, _, _ in mfd if n > critical and t >= peak_end_s]
    if not over:
        return 0.0
    return None if over[-1] == mfd[-1][0] else float(over[-1] - peak_end_s)


def bus_times(tripinfo: Path, min_depart_s: float) -> dict[str, float]:
    """ESHOT buses that departed after the warm-up: mean time and time lost per km driven."""
    n = dur = loss = length = 0.0
    for _, el in ET.iterparse(str(tripinfo), events=("end",)):
        if el.tag == "tripinfo":
            if el.get("vType") == "bus" and float(el.get("depart")) >= min_depart_s:
                n += 1
                dur += float(el.get("duration"))
                loss += float(el.get("timeLoss"))
                length += float(el.get("routeLength"))
            el.clear()
    km = length / 1000
    return {"buses": n, "min_per_km": dur / 60 / km if km else math.nan,
            "delay_s_per_km": loss / km if km else math.nan}  # fmt: skip
