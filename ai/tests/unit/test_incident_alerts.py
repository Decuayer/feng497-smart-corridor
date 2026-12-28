"""Incident-aware alerts: incident state, no leakage, classifier value, online monitor."""

from __future__ import annotations

import types
from datetime import datetime

import numpy as np
import pandas as pd

from corridor_ai.common.contracts import validate
from corridor_ai.forecasting.alerts import (
    MIN_HISTORY,
    AlertConfig,
    ExceedanceClassifier,
    features,
    incident_state,
    onsets_anticipated,
)
from corridor_ai.forecasting.backtest import Dataset, neighbours
from corridor_ai.forecasting.models import BINS_PER_DAY
from corridor_ai.forecasting.online import OnlineAlertMonitor

ORDER = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"]
DETS = ["lozan:eb", "montro:eb", "cankaya:eb", "konak_pier:eb", "montro:wb"]


def test_incident_state_spills_back_upstream_only_in_the_same_direction():
    bin_end = np.arange(1, 13) * 300.0
    spans = [(ORDER.index("cankaya"), "eb", 900.0, 2100.0)]  # detected 15 min, cleared 35 min
    s = incident_state(bin_end, DETS, spans, ORDER, AlertConfig())
    j = {d: k for k, d in enumerate(DETS)}
    act = (bin_end >= 900) & (bin_end < 2100)
    assert (s["here"][:, j["cankaya:eb"]] == act).all()
    assert (s["dist"][act, j["montro:eb"]] == 2).all() and (
        s["dist"][act, j["lozan:eb"]] == 3
    ).all()
    assert (s["dist"][:, j["konak_pier:eb"]] == -1).all()  # downstream of the incident
    assert (s["dist"][:, j["montro:wb"]] == -1).all()  # other direction
    assert s["since_min"][act, j["cankaya:eb"]][0] == 0.0
    after = (bin_end >= 2100) & (bin_end < 2100 + 1800)
    assert (s["cleared_min"][after, j["montro:eb"]] >= 0).all()


def test_features_use_only_data_up_to_the_origin():
    rng = np.random.default_rng(0)
    Y, H = rng.random((200, 2)) * 30, rng.random((200, 2)) * 5
    tod = np.arange(200) % BINS_PER_DAY
    inc = {k: np.zeros((200, 2)) for k in ("here", "dist", "since_min", "cleared_min")}
    o = np.array([50])
    a = features(Y, H, [None, 0], [1, None], tod, o, inc)
    Y2, H2 = Y.copy(), H.copy()
    Y2[51:], H2[51:] = np.nan, np.nan
    np.testing.assert_array_equal(a, features(Y2, H2, [None, 0], [1, None], tod, o, inc))


def _incident_world(days=6, seed=0):
    """Two detectors; after each detected incident the density jumps above 40 after 15-25 min."""
    rng = np.random.default_rng(seed)
    T = days * BINS_PER_DAY
    Y = 10 + rng.normal(0, 2, (T, 2))
    spans = []
    for d in range(days):
        for _ in range(3):
            j = int(rng.integers(2))
            s = d * BINS_PER_DAY + int(rng.integers(40, 250))
            Y[s + 4 : s + 12, j] = 50 + rng.normal(0, 2, 8)
            spans.append((j, s))
    H = Y / 5
    times = pd.date_range("2026-03-02", periods=T, freq="5min")
    dets = ["lozan:eb", "montro:eb"]
    up, down = neighbours(dets, ORDER)
    ctx = {"time_of_day_bin": np.arange(T) % BINS_PER_DAY, "upstream": up, "downstream": down}
    inc = {k: np.full((T, 2), -1.0) for k in ("dist", "since_min", "cleared_min")}
    inc["here"] = np.zeros((T, 2))
    for j, s in spans:
        inc["here"][s : s + 12, j] = 1
        inc["dist"][s : s + 12, j] = 0
        inc["since_min"][s : s + 12, j] = np.arange(12) * 5
    return Dataset(times, dets, Y, H, ctx), inc


def test_incident_flags_let_the_classifier_anticipate_jams():
    ds, inc = _incident_world()
    fit_end = 4 * BINS_PER_DAY
    origins = np.arange(fit_end, len(ds.Y) - 3)
    res = {}
    for flag in (False, True):
        clf = ExceedanceClassifier(AlertConfig(max_iter=100), 40.0, 3, flag)
        clf.fit(ds, fit_end, inc)
        p = clf.predict_proba(ds, origins, inc)
        res[flag] = onsets_anticipated(p, ds.Y, origins, 3, 40.0, 0.5)
    assert res[True]["onsets"] > 0
    assert res[True]["anticipated"] >= 0.8 * res[True]["onsets"]
    assert res[False]["anticipated"] <= 0.2 * res[False]["onsets"]


# ---------------------------------------------------------------- online
class _StubModel:
    """P = 0.9 if the 'incident here' feature is set, else 0.1."""

    here_col = 5 + 2 + 3 + 4 + 2  # lags, rolls, trend+halting(2), neighbours(4), tod(2)

    def predict_proba(self, X):
        p = np.where(X[:, self.here_col] == 1, 0.9, 0.1)
        return np.column_stack([1 - p, p])


def _det(cid, appr, edge):
    return types.SimpleNamespace(detector_id=f"{cid}:{appr}", intersection_id=cid, approach=appr,
                                 edge=edge, length_m=500.0, lanes=2)  # fmt: skip


def _run_monitor(event_type, seconds=3000):
    dets = [_det("lozan", "eb", "J1_J2"), _det("montro", "eb", "J2_J3")]
    bundle = {"model": _StubModel(), "detectors": [d.detector_id for d in dets],
              "threshold": 40.0, "horizon_bins": 3, "bin_min": 5,
              "config": {"detect_delay_s": 60, "clear_delay_s": 60}}  # fmt: skip
    inc_events = [{"event_type": event_type, "correlation_id": "inc-1", "sim_time_s": 600.0,
                   "data": {"detector_id": "lozan:eb"}}]  # fmt: skip
    mon = OnlineAlertMonitor(bundle, dets, ORDER, datetime(2026, 3, 16, 7, 0), inc_events)
    edge = types.SimpleNamespace(getLastStepVehicleNumber=lambda e: 10,
                                 getLastStepHaltingNumber=lambda e: 2)  # fmt: skip
    sim = types.SimpleNamespace(api=types.SimpleNamespace(edge=edge), time_s=0.0)
    for t in range(1, seconds + 1):
        sim.time_s = float(t)
        mon(sim)
    return mon


def test_online_monitor_alerts_once_per_episode_on_lane_closures_only():
    mon = _run_monitor("lane_blocked")
    assert len(mon.events) == 1  # hysteresis: P stays high, no repeat
    e = mon.events[0]
    validate("system_log_event", e)
    assert e["event_type"] == "forecast_alert" and e["intersection_id"] == "lozan"
    assert e["sim_time_s"] == (MIN_HISTORY + 1) * 300  # first bin end with enough history
    assert e["data"]["probability_pct"] == 90 and e["data"]["density_now"] == 10.0
    assert mon.outcomes()[0]["exceeded"] is False
    assert _run_monitor("accident_detected").events == []  # model trained on closures only
