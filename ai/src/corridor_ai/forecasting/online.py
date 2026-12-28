"""Online incident-aware alerts in a running simulation -> ``forecast_alert`` log events.

A CorridorSim hook (run after the incident script, so camera detections are
known) that, on the arterial approach detectors:

1. averages vehicles and halting vehicles per second into 5-min bins (as in the
   forecasting data: density = vehicles / (length km × lanes));
2. at every bin end with >= 35 min of history, builds the features of
   ``alerts.ExceedanceClassifier`` (short memory + incident state from the
   camera events seen so far) and computes P(density > threshold in 15 min);
   Only ``lane_blocked`` detections count as incidents: the model was trained on
   lane closures only (ASSUMPTION; stopped-vehicle accidents need their own data);
3. emits a ``forecast_alert`` event when P reaches ``level_on`` for a detector
   that is not already alerted (re-armed when P falls below ``level_off``).

The model is the one fitted by ``python -m corridor_ai.forecasting.alerts``
(local joblib, never committed). After the run, ``outcomes`` checks each alert
against the measured density 15 min later (for the manifest).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

import numpy as np

from corridor_ai.common.log_events import build_log_event
from corridor_ai.forecasting.alerts import MIN_HISTORY, AlertConfig, features, incident_state

APPROACH = {"eb": "eastbound", "wb": "westbound"}


class OnlineAlertMonitor:
    def __init__(self, bundle: dict[str, Any], detectors, order: list[str], clock_start: datetime,
                 incident_events: list[dict], level_on: float = 0.5, level_off: float = 0.3,
                 incident_types: tuple[str, ...] = ("lane_blocked",)) -> None:  # fmt: skip
        by_id = {d.detector_id: d for d in detectors}
        self.ids: list[str] = list(bundle["detectors"])
        self.dets = [by_id[i] for i in self.ids]
        self.model, self.thr = bundle["model"], float(bundle["threshold"])
        self.h, self.bin_s = int(bundle["horizon_bins"]), int(bundle["bin_min"]) * 60
        self.cfg = AlertConfig(**{k: tuple(v) if isinstance(v, list) else v
                                  for k, v in bundle["config"].items()})  # fmt: skip
        self.order, self.start = order, clock_start
        self.incident_events = incident_events  # live list (IncidentScript.events)
        self.level_on, self.level_off = level_on, level_off
        # ASSUMPTION: the model was trained on lane closures only (forecasting scenario), so only
        # lane_blocked detections feed its incident features; accidents need their own data.
        self.incident_types = incident_types
        pos = {d.detector_id: j for j, d in enumerate(self.dets)}
        self.up, self.down = [], []
        for d in self.dets:
            k = order.index(d.intersection_id)
            u, w = (k - 1, k + 1) if d.approach == "eb" else (k + 1, k - 1)
            for i, dest in ((u, self.up), (w, self.down)):
                dest.append(pos.get(f"{order[i]}:{d.approach}") if 0 <= i < len(order) else None)
        n = len(self.dets)
        self.acc_v, self.acc_h, self.cnt = np.zeros(n), np.zeros(n), 0
        self.Y: list[np.ndarray] = []
        self.H: list[np.ndarray] = []
        self.active = np.zeros(n, bool)
        self.events: list[dict[str, Any]] = []
        self.alerts: list[dict[str, Any]] = []

    def _spans(self) -> list[tuple]:
        det_t, clr_t = {}, {}
        for e in self.incident_events:
            cid = e.get("correlation_id")
            if e["event_type"] in self.incident_types:
                det_t[cid] = (e["data"]["detector_id"], e["sim_time_s"])
            elif e["event_type"] == "lane_cleared":
                clr_t[cid] = e["sim_time_s"]
        out = []
        for cid, (det, s0) in det_t.items():
            icid, appr = det.split(":")
            out.append((self.order.index(icid), appr, s0, clr_t.get(cid, np.inf)))
        return out

    def __call__(self, sim) -> None:
        api = sim.api
        for j, d in enumerate(self.dets):
            self.acc_v[j] += api.edge.getLastStepVehicleNumber(d.edge) / (
                d.length_m / 1000 * d.lanes
            )
            self.acc_h[j] += api.edge.getLastStepHaltingNumber(d.edge)
        self.cnt += 1
        t = int(sim.time_s)
        if t % self.bin_s:
            return
        self.Y.append(self.acc_v / self.cnt)
        self.H.append(self.acc_h / self.cnt)
        self.acc_v, self.acc_h, self.cnt = np.zeros(len(self.dets)), np.zeros(len(self.dets)), 0
        o = len(self.Y) - 1
        if o < MIN_HISTORY:
            return
        Y, H = np.array(self.Y), np.array(self.H)
        bin_end = (np.arange(len(Y)) + 1) * float(self.bin_s)
        inc = incident_state(bin_end, self.ids, self._spans(), self.order, self.cfg)
        tod = np.array([((self.start + timedelta(seconds=k * self.bin_s)).hour * 60
                         + (self.start + timedelta(seconds=k * self.bin_s)).minute)
                        // (self.bin_s // 60) for k in range(len(Y))])  # fmt: skip
        X = features(Y, H, self.up, self.down, tod, np.array([o]), inc)
        p = self.model.predict_proba(X)[:, 1]  # one row per detector (detector-major)
        for j, d in enumerate(self.dets):
            if p[j] >= self.level_on and not self.active[j]:
                self.active[j] = True
                self._emit(t, j, d, float(p[j]), float(Y[o, j]), o)
            elif p[j] < self.level_off:
                self.active[j] = False

    def _emit(self, t: int, j: int, d, p: float, now: float, origin: int) -> None:
        appr = APPROACH.get(d.approach, d.approach)
        horizon = self.h * self.bin_s // 60
        cid = str(uuid.uuid4())
        self.events.append(build_log_event(
            "ai", "warning", "forecast_alert",
            f"Density on the {appr} approach is expected to exceed {self.thr:g} veh/km/lane "
            f"within {horizon} min (probability {round(100 * p)} %, now {now:.0f}).",
            t, d.intersection_id,
            {"detector_id": d.detector_id, "approach": appr, "probability_pct": round(100 * p),
             "threshold": self.thr, "horizon_min": horizon,
             "density_now": round(now, 1)}, cid))  # fmt: skip
        self.alerts.append({"correlation_id": cid, "detector_id": d.detector_id,
                            "intersection_id": d.intersection_id, "sim_time_s": t,
                            "origin_bin": origin, "probability": round(p, 3)})  # fmt: skip

    def outcomes(self) -> list[dict[str, Any]]:
        """Each alert with whether the density 15 min later exceeded the threshold."""
        Y = np.array(self.Y)
        pos = {d.detector_id: j for j, d in enumerate(self.dets)}
        out = []
        for a in self.alerts:
            tgt = a["origin_bin"] + self.h
            ex = None if tgt >= len(Y) else bool(Y[tgt, pos[a["detector_id"]]] > self.thr)
            out.append(a | {"exceeded": ex})
        return out
