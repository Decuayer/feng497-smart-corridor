"""Synthetic ``system_log_event`` logs from SUMO runs, with a ground-truth manifest.

Real system logs do not exist yet (the backend log store is Ario's, DRAFT
schema). For development and the acceptance test, each scenario is one SUMO run
on the PLACEHOLDER ``toy_corridor`` with fixed-time control:

* **injected incidents** on arterial approaches, drawn per scenario:
  - ``accident``: a vehicle on the approach is stopped in its lane
    (``vehicle.setStop``) for the incident duration; followers queue or change lane;
  - ``lane_closure``: the lane is closed to cars (``lane.setDisallowed``).
  An edge camera "reports" each incident after a detection delay
  (``accident_detected`` / ``lane_blocked``) and its end (``lane_cleared``).
  ASSUMPTION: every incident is detected (``detection_prob`` = 1);
* **emergency vehicles** on the KPI corridor, handled by the TASK-302
  ``PreemptionManager``, which logs requests, preemptions, releases and recoveries;
* a **queue monitor** on every approach (measured, not injected): a
  ``queue_threshold_exceeded`` event when the halting queue per lane stays above
  ``queue_on_per_lane`` for ``queue_sustain_s``, and an ``other`` /
  ``queue_normal`` event when it stays below ``queue_off_per_lane`` for ``queue_clear_s``;
* **log-only sensor faults** (``sensor_offline`` / ``sensor_online``). They do
  not change the simulation; the queue monitor ignores that approach meanwhile.

Every event has ``synthetic: true`` and is schema-valid. Timestamps are local
Izmir time (+03:00) from the scenario's start label; the simulation itself has
constant demand (the label is only a clock, ASSUMPTION). Each scenario writes
``events.jsonl`` and ``manifest.json`` (what was injected, for evaluation).

    python -m corridor_ai.decision_support.synthetic_logs --name synthetic_v1 --jobs 10
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import time
import uuid
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import numpy as np

from corridor_ai.common.contracts import validate
from corridor_ai.common.log_events import build_log_event
from corridor_ai.common.paths import RUNS_DIR

LOCAL_TZ = "+03:00"  # Europe/Istanbul, no DST


@dataclass(frozen=True)
class SyntheticLogConfig:
    fixture: str = "toy_corridor"
    n_scenarios: int = 20
    base_seed: int = 60000
    duration_s: int = 5400
    start_date: str = "2026-03-16"
    start_times: tuple[str, ...] = ("06:30", "07:00", "07:30", "08:00", "12:00", "16:30", "17:00",
                                    "17:30")  # fmt: skip
    demand_scales: tuple[float, ...] = (0.8, 1.0, 1.2)
    incidents_min: int = 1
    incidents_max: int = 2
    accident_share: float = 0.5
    incident_min_s: int = 600
    incident_max_s: int = 1800
    incident_earliest_s: int = 600
    detection_delay_s: tuple[int, int] = (20, 90)
    detection_prob: float = 1.0  # ASSUMPTION: the edge camera reports every incident
    ev_max: int = 2
    sensor_fault_prob: float = 0.3
    queue_check_s: int = 10
    queue_on_per_lane: float = 8.0  # ASSUMPTION
    queue_off_per_lane: float = 4.0
    queue_sustain_s: int = 60
    queue_clear_s: int = 120
    # incident-aware forecast alerts (forecasting/alerts.py); skipped if the file is missing
    forecast_model: str | None = "ai/runs/forecasting/toy_28d/alerts/clf_inc.joblib"


def local_iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + LOCAL_TZ


def retime(events: list[dict[str, Any]], start: datetime) -> list[dict[str, Any]]:
    """Set each event's timestamp to the scenario clock (start + sim_time_s)."""
    for e in events:
        e["timestamp"] = local_iso(start + timedelta(seconds=float(e["sim_time_s"])))
        validate("system_log_event", e)
    return events


# ------------------------------------------------------------------ plan
@dataclass
class PlannedIncident:
    incident_id: str
    kind: str  # accident | lane_closure
    intersection_id: str
    detector_id: str
    approach: str
    edge: str
    start_s: int
    end_s: int
    detect_delay_s: int
    clear_delay_s: int
    lane: str = ""  # set when the incident actually starts
    actual_start_s: int | None = None
    vehicle_id: str | None = None
    status: str = "planned"


@dataclass
class SensorFault:
    detector_id: str
    intersection_id: str
    start_s: int
    end_s: int


@dataclass
class ScenarioPlan:
    index: int
    seed: int
    start: str  # local ISO
    scale: float
    n_ev: int
    incidents: list[PlannedIncident] = field(default_factory=list)
    sensor_faults: list[SensorFault] = field(default_factory=list)


def plan_scenario(cfg: SyntheticLogConfig, index: int, detectors) -> ScenarioPlan:
    seed = cfg.base_seed + index
    rng = np.random.default_rng(seed + 2_000_000)
    day = datetime.fromisoformat(cfg.start_date) + timedelta(days=index)
    hh, mm = (int(x) for x in cfg.start_times[int(rng.integers(len(cfg.start_times)))].split(":"))
    start = day.replace(hour=hh, minute=mm)
    plan = ScenarioPlan(index, seed, local_iso(start),
                        float(cfg.demand_scales[int(rng.integers(len(cfg.demand_scales)))]),
                        int(rng.integers(0, cfg.ev_max + 1)))  # fmt: skip
    arterial = [d for d in detectors if d.arterial]
    n_inc = int(rng.integers(cfg.incidents_min, cfg.incidents_max + 1))
    used: set[str] = set()
    for k in range(n_inc):
        free = [d for d in arterial if d.intersection_id not in used]
        d = free[int(rng.integers(len(free)))]
        used.add(d.intersection_id)  # at most one incident per intersection (clear ground truth)
        dur = int(rng.integers(cfg.incident_min_s, cfg.incident_max_s + 1))
        latest = cfg.duration_s - dur - 300
        s = int(rng.integers(cfg.incident_earliest_s, max(latest, cfg.incident_earliest_s + 1)))
        kind = "accident" if rng.random() < cfg.accident_share else "lane_closure"
        lo, hi = cfg.detection_delay_s
        plan.incidents.append(PlannedIncident(
            f"inc-{start:%Y%m%d}-{index:02d}-{k}", kind, d.intersection_id, d.detector_id,
            d.approach, d.edge, s, s + dur, int(rng.integers(lo, hi + 1)),
            int(rng.integers(lo, hi + 1)),
        ))  # fmt: skip
    if rng.random() < cfg.sensor_fault_prob:
        d = detectors[int(rng.integers(len(detectors)))]
        s = int(rng.integers(300, cfg.duration_s - 1500))
        plan.sensor_faults.append(
            SensorFault(d.detector_id, d.intersection_id, s, s + int(rng.integers(300, 1201)))
        )
    plan.incidents.sort(key=lambda i: i.start_s)
    return plan


# ------------------------------------------------------------------ hooks
APPROACH_NAME = {"eb": "eastbound", "wb": "westbound", "n": "northern", "s": "southern"}


class IncidentScript:
    """CorridorSim hook: starts/ends incidents and emits the edge-camera events."""

    def __init__(self, incidents: list[PlannedIncident], detection_prob: float, rng) -> None:
        self.incidents = incidents
        self.detected = {i.incident_id: rng.random() < detection_prob for i in incidents}
        self.events: list[dict[str, Any]] = []
        self.pending: list[tuple[int, str, PlannedIncident]] = []  # (time, what, incident)

    def _start(self, sim, inc: PlannedIncident, t: int) -> bool:
        api = sim.api
        if inc.kind == "lane_closure":
            inc.lane = f"{inc.edge}_0"  # right lane
            api.lane.setDisallowed(inc.lane, ["passenger"])
            return True
        # accident: stop a vehicle on the approach, at least 30 m before the stop line
        length = api.lane.getLength(f"{inc.edge}_0")
        for vid in api.edge.getLastStepVehicleIDs(inc.edge):
            pos = api.vehicle.getLanePosition(vid)
            stop_pos = pos + 25.0
            if stop_pos > length - 30.0 or api.vehicle.getVehicleClass(vid) != "passenger":
                continue
            lane_idx = api.vehicle.getLaneIndex(vid)
            try:
                api.vehicle.setLaneChangeMode(vid, 0)
                api.vehicle.setStop(vid, inc.edge, pos=stop_pos, laneIndex=lane_idx,
                                    duration=float(inc.end_s - t))  # fmt: skip
            except Exception:  # noqa: BLE001 - libsumo raises TraCIException
                continue
            inc.vehicle_id, inc.lane = vid, f"{inc.edge}_{lane_idx}"
            return True
        return False

    def __call__(self, sim) -> None:
        t = int(sim.time_s)
        for inc in self.incidents:
            if inc.status == "planned" and t >= inc.start_s:
                if self._start(sim, inc, t):
                    inc.status, inc.actual_start_s = "active", t
                    inc.end_s = max(inc.end_s, t + 300)
                    if self.detected[inc.incident_id]:
                        self.pending.append((t + inc.detect_delay_s, "start", inc))
                elif t > inc.start_s + 300:
                    inc.status = "skipped"  # no vehicle to stop within 5 min
            elif inc.status == "active" and t >= inc.end_s:
                if inc.kind == "lane_closure":
                    sim.api.lane.setDisallowed(inc.lane, [])
                inc.status = "ended"
                if self.detected[inc.incident_id]:
                    self.pending.append((t + inc.clear_delay_s, "end", inc))
        for item in [p for p in self.pending if p[0] <= t]:
            self.pending.remove(item)
            self._log(t, item[1], item[2])

    def _log(self, t: int, what: str, inc: PlannedIncident) -> None:
        appr = APPROACH_NAME[inc.approach]
        if what == "start":
            if inc.kind == "accident":
                etype, sev = "accident_detected", "error"
                msg = (
                    f"Camera detected a stopped vehicle (possible accident) on the {appr} approach."
                )
            else:
                etype, sev = "lane_blocked", "warning"
                msg = f"Camera detected a closed lane on the {appr} approach."
        else:
            etype, sev, msg = "lane_cleared", "info", f"Lane on the {appr} approach is clear again."
        ev = build_log_event("edge", sev, etype, msg, t, inc.intersection_id,
                             {"approach": appr, "detector_id": inc.detector_id},
                             inc.incident_id)  # fmt: skip
        ev["lane_id"] = inc.lane
        self.events.append(ev)


class QueueMonitor:
    """CorridorSim hook: threshold events on the halting queue of every approach."""

    def __init__(self, detectors, cfg: SyntheticLogConfig, faults: list[SensorFault]) -> None:
        self.detectors, self.cfg, self.faults = detectors, cfg, faults
        self.above = {d.detector_id: 0 for d in detectors}
        self.below = {d.detector_id: 0 for d in detectors}
        self.open: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []

    def _offline(self, det: str, t: int) -> bool:
        return any(f.detector_id == det and f.start_s <= t < f.end_s for f in self.faults)

    def __call__(self, sim) -> None:
        t = int(sim.time_s)
        c = self.cfg
        if t % c.queue_check_s:
            return
        for d in self.detectors:
            key = d.detector_id
            approach = APPROACH_NAME.get(d.approach, d.approach)  # toy code or a compass side
            if self._offline(key, t):
                self.above[key] = self.below[key] = 0
                continue
            q = int(sim.api.edge.getLastStepHaltingNumber(d.edge))
            per_lane = q / d.lanes
            ep = self.open.get(key)
            if ep is None:
                self.above[key] = (
                    self.above[key] + c.queue_check_s if per_lane >= c.queue_on_per_lane else 0
                )  # noqa: E501
                if self.above[key] >= c.queue_sustain_s:
                    cid = str(uuid.uuid4())
                    self.open[key] = {"t0": t, "peak": q, "cid": cid}
                    self.below[key] = 0
                    self.events.append(build_log_event(
                        "ai", "warning", "queue_threshold_exceeded",
                        f"Queue of {q} halting vehicles on the "
                        f"{approach} approach "
                        f"(threshold {c.queue_on_per_lane * d.lanes:g}).",
                        t, d.intersection_id,
                        {"approach": approach, "detector_id": key,
                         "queue_vehicles": q, "threshold_vehicles": c.queue_on_per_lane * d.lanes},
                        cid))  # fmt: skip
            else:
                ep["peak"] = max(ep["peak"], q)
                self.below[key] = (
                    self.below[key] + c.queue_check_s if per_lane <= c.queue_off_per_lane else 0
                )  # noqa: E501
                if self.below[key] >= c.queue_clear_s:
                    self.open.pop(key)
                    self.above[key] = 0
                    dur = t - ep["t0"]
                    self.events.append(build_log_event(
                        "ai", "info", "other",
                        f"Queue on the {approach} approach back below threshold "
                        f"(peak {ep['peak']} vehicles).",
                        t, d.intersection_id,
                        {"subtype": "queue_normal", "approach": approach,
                         "detector_id": key, "peak_queue_vehicles": ep["peak"], "duration_s": dur},
                        ep["cid"]))  # fmt: skip


def sensor_events(faults: list[SensorFault]) -> list[dict[str, Any]]:
    out = []
    for f in faults:
        det = f.detector_id.split(":")[1]
        appr = APPROACH_NAME[det]
        cid = str(uuid.uuid4())
        out.append(build_log_event("edge", "warning", "sensor_offline",
                                   f"Camera on the {appr} approach stopped sending data.",
                                   f.start_s, f.intersection_id, {"detector_id": f.detector_id},
                                   cid))  # fmt: skip
        out.append(build_log_event("edge", "info", "sensor_online",
                                   f"Camera on the {appr} approach is sending data again.",
                                   f.end_s, f.intersection_id, {"detector_id": f.detector_id},
                                   cid))  # fmt: skip
    return out


# -------------------------------------------------------------------- run
def _forecast_monitor(cfg: SyntheticLogConfig, detectors, order, start, incident_events):
    """OnlineAlertMonitor from the fitted alert model, or None if it is not available."""
    if not cfg.forecast_model:
        return None
    from corridor_ai.common.config import _find

    path = _find(cfg.forecast_model)
    if not path.exists():
        return None
    import joblib

    from corridor_ai.forecasting.online import OnlineAlertMonitor

    return OnlineAlertMonitor(joblib.load(path), detectors, order, start, incident_events)


def run_scenario(cfg: SyntheticLogConfig, index: int, out_dir: Path) -> dict[str, Any]:
    from corridor_ai.common.config import load_experiment_config
    from corridor_ai.common.registry import load_fixture
    from corridor_ai.control.fixed_time import fixed_time_controller
    from corridor_ai.emergency.preemption import PreemptionManager
    from corridor_ai.emergency.scenario import write_ev_routes
    from corridor_ai.forecasting.scenario import toy_detectors
    from corridor_ai.sim.core import CorridorSim

    if cfg.fixture != "toy_corridor":
        raise ValueError("synthetic logs are only defined for toy_corridor (placeholder)")
    fixture = load_fixture(cfg.fixture)
    detectors = toy_detectors(fixture)
    plan = plan_scenario(cfg, index, detectors)
    ecfg = load_experiment_config("ai/configs/emergency.yaml", overrides={
        "fixture": cfg.fixture, "sim.warmup_s": 0, "sim.horizon_s": cfg.duration_s,
        "sim.write_tripinfo": False, "emergency.ev_count": plan.n_ev,
        "emergency.ev_first_after_warmup_s": 600, "emergency.ev_last_before_end_s": 900,
    })  # fmt: skip
    extra = [write_ev_routes(fixture, ecfg, plan.seed, cfg.duration_s)] if plan.n_ev else []
    sim = CorridorSim(fixture, ecfg, plan.seed, output_dir=None, scale=plan.scale,
                      end_s=cfg.duration_s, extra_route_files=extra)  # fmt: skip
    rng = np.random.default_rng(plan.seed + 3_000_000)
    script = IncidentScript(plan.incidents, cfg.detection_prob, rng)
    monitor = QueueMonitor(detectors, cfg, plan.sensor_faults)
    manager = PreemptionManager(fixture, ecfg, enabled=True)
    start = datetime.fromisoformat(plan.start).replace(tzinfo=None)
    fc = _forecast_monitor(cfg, detectors, list(fixture.agents), start, script.events)
    sim.start()
    sim.second_hooks += [script, manager.update, monitor] + ([fc] if fc else [])
    base = fixed_time_controller(sim.models, ecfg.limits)
    try:
        while not sim.done:
            req = base.act(sim)
            req.update(manager.requests(sim))
            sim.step_second(req)
    finally:
        metrics = sim.close()
    events = (
        script.events + monitor.events + list(manager.events) + sensor_events(plan.sensor_faults)
        + (fc.events if fc else [])
    )  # fmt: skip
    events.sort(key=lambda e: (e["sim_time_s"], e["event_type"]))
    retime(events, start)

    def clock(s: float | None) -> str | None:
        return None if s is None else (start + timedelta(seconds=float(s))).strftime("%H:%M")

    evs = sorted({e["correlation_id"]: e for e in manager.events
                  if e["event_type"] == "emergency_request_received"}.values(),
                 key=lambda e: e["sim_time_s"])  # fmt: skip
    manifest = {
        "scenario": index, "seed": plan.seed, "start": plan.start,
        "end": local_iso(start + timedelta(seconds=cfg.duration_s)),
        "date": start.date().isoformat(), "fixture": cfg.fixture, "demand_scale": plan.scale,
        "controller": "fixed_time + emergency preemption", "synthetic": True,
        "incidents": [dataclasses.asdict(i) | {"start_hhmm": clock(i.actual_start_s),
                                               "end_hhmm": clock(i.end_s),
                                               "detected": script.detected[i.incident_id]}
                      for i in plan.incidents],
        "emergency_vehicles": [{"correlation_id": e["correlation_id"], "request_hhmm":
                                clock(e["sim_time_s"]), "message": e["message"]} for e in evs],
        "sensor_faults": [dataclasses.asdict(f) | {"start_hhmm": clock(f.start_s),
                                                   "end_hhmm": clock(f.end_s)}
                          for f in plan.sensor_faults],
        "forecast_alerts": None if fc is None else [
            a | {"hhmm": clock(a["sim_time_s"])} for a in fc.outcomes()],
        "n_events": len(events),
        "events_by_type": {k: sum(e["event_type"] == k for e in events)
                           for k in sorted({e["event_type"] for e in events})},
        "safety_violations": metrics["safety_violations"],
        "drift_mismatches": metrics["drift_mismatches"],
        "disclaimer": fixture.disclaimer,
    }  # fmt: skip
    d = out_dir / f"scenario_{index:02d}"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "events.jsonl", "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    (d / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), "utf-8")
    return manifest


def _worker(args):
    cfg, index, out_dir = args
    return run_scenario(cfg, index, out_dir)


def generate(cfg: SyntheticLogConfig, out_dir: Path, jobs: int) -> list[dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks = [(cfg, i, out_dir) for i in range(cfg.n_scenarios)]
    if jobs <= 1:
        return [_worker(t) for t in tasks]
    with ProcessPoolExecutor(jobs, mp_context=get_context("spawn")) as pool:
        return list(pool.map(_worker, tasks))


def load_scenario(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    events = [json.loads(line) for line in (path / "events.jsonl").read_text("utf-8").splitlines()
              if line.strip()]  # fmt: skip
    return events, json.loads((path / "manifest.json").read_text("utf-8"))


def main(argv: list[str] | None = None) -> None:
    from corridor_ai.decision_support.config import load_llm_config

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default="ai/configs/llm.yaml")
    ap.add_argument("--name", default="synthetic_v1")
    ap.add_argument("--scenarios", type=int, default=None)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    args = ap.parse_args(argv)
    cfg = load_llm_config(args.config).synthetic
    if args.scenarios:
        cfg = dataclasses.replace(cfg, n_scenarios=args.scenarios)
    out = RUNS_DIR / "decision_support" / args.name
    t0 = time.time()
    mans = generate(cfg, out, args.jobs)
    (out / "config.json").write_text(json.dumps(dataclasses.asdict(cfg), indent=1), "utf-8")
    inc = [i for m in mans for i in m["incidents"]]
    print(f"{len(mans)} scenarios, {sum(m['n_events'] for m in mans)} events, "
          f"{sum(i['status'] == 'ended' for i in inc)}/{len(inc)} incidents injected, "
          f"{sum(len(m['emergency_vehicles']) for m in mans)} EVs, "
          f"violations {sum(m['safety_violations'] for m in mans):.0f}, "
          f"drift {sum(m['drift_mismatches'] for m in mans):.0f}, {time.time() - t0:.0f} s -> {out}")  # fmt: skip  # noqa: E501


if __name__ == "__main__":
    main()
