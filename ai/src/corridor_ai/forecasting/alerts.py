"""Incident-aware bottleneck alerts: P(density > threshold in 15 min).

The Gaussian alerts of backtest.py (forecast ± RMSE) find few heavy-congestion
events (GBM recall 0.07): most are jams caused by incidents, which a pure
time-series forecast cannot see coming. Here a direct **exceedance classifier**
(HistGradientBoostingClassifier) uses:

* short-memory detector state (density lags up to 30 min, rolling means, trend,
  halting vehicles and its trend, upstream/downstream neighbour level and trend);
* time of day (sin/cos);
* **incident state from the log**: an incident detected on this approach or any
  approach downstream in the same direction (hops away; spillback), minutes since
  detection, and minutes since a recent clear (queue dissolving). The
  state is known from detection (start + ``detect_delay_s``) until the clear
  event (end + ``clear_delay_s``), as an edge camera would report it
  (ASSUMPTION: 60 s delays, every incident detected).

Only data up to the origin is used. Short memory (≤ 30 min, no seasonal lags)
keeps the model usable online, e.g. in the synthetic logs after 30 min of history.

Evaluation: the same rolling origins as the backtest (daily refit, every 15 min
over the test days), against the Gaussian alerts of ``naive`` and ``gbm`` and
against the classifier **without** the incident flags (ablation). Metrics:
precision / recall / F1 per (origin, detector) at P >= 0.5 and 0.3, and
**onsets anticipated**: jam onsets (first bin above the threshold, not above it
at the origin) that were alerted 15 min ahead.

    python -m corridor_ai.forecasting.alerts --data ai/runs/forecasting/toy_28d

Outputs: <data>/alerts/alerts.json, summary.md and clf_inc.joblib (final model
fitted on all days; local only, never committed).
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from corridor_ai.forecasting.backtest import (
    BacktestConfig,
    Dataset,
    alert_probabilities,
    alert_scores,
    load_dataset,
    rolling_origin,
)
from corridor_ai.forecasting.models import BINS_PER_DAY

LAGS = (0, 1, 2, 3, 6)  # bins (5 min): up to 30 min
ROLL = (3, 6)
MIN_HISTORY = max(LAGS + ROLL)


@dataclass(frozen=True)
class AlertConfig:
    detect_delay_s: int = 60  # ASSUMPTION: camera detection delay
    clear_delay_s: int = 60
    max_iter: int = 300
    learning_rate: float = 0.05
    seed: int = 0
    levels: tuple[float, ...] = (0.5, 0.3)
    max_hops: int = 5  # downstream intersections whose incidents count (whole corridor)
    recent_clear_min: float = 30.0


# --------------------------------------------------------------- incidents
def incident_arrays(times, detectors: list[str], manifests: list[dict], order: list[str],
                    cfg: AlertConfig, bin_min: int = 5) -> dict[str, np.ndarray]:  # fmt: skip
    """Incident state known at the end of each bin, per arterial detector.

    * ``here``: an incident is active (detected, not yet cleared) on this approach;
    * ``dist``: hops to the nearest active incident downstream in the same direction
      (0 = this approach, -1 = none): queues spill back over several intersections;
    * ``since_min``: minutes since that incident was detected (-1 = none);
    * ``cleared_min``: minutes since an incident here or downstream was cleared,
      within ``recent_clear_min`` (-1 otherwise): the queue still has to dissolve.
    """
    t0 = times[0].to_pydatetime()
    bin_end = np.array([(t.to_pydatetime() - t0).total_seconds() for t in times]) + bin_min * 60
    spans = []  # (corridor index, approach, detected s, cleared s)
    for man in manifests:
        for inc in man.get("incidents", []):
            cid, appr = inc["detector_id"].split(":")
            s0 = (datetime.fromisoformat(inc["start"]) - t0).total_seconds() + cfg.detect_delay_s
            s1 = (datetime.fromisoformat(inc["end"]) - t0).total_seconds() + cfg.clear_delay_s
            spans.append((order.index(cid), appr, s0, s1))
    return incident_state(bin_end, detectors, spans, order, cfg)


def incident_state(bin_end: np.ndarray, detectors: list[str], spans: list[tuple],
                   order: list[str], cfg: AlertConfig) -> dict[str, np.ndarray]:  # fmt: skip
    """Core of ``incident_arrays`` on explicit spans (corridor index, approach, detected s,
    cleared s; ``inf`` while not cleared). Also used online by the synthetic-log monitor."""
    T, n = len(bin_end), len(detectors)
    here = np.zeros((T, n))
    dist = np.full((T, n), -1.0)
    since = np.full((T, n), -1.0)
    cleared = np.full((T, n), -1.0)
    for j, det in enumerate(detectors):
        cid, appr = det.split(":")
        k = order.index(cid)
        for ik, iappr, s0, s1 in spans:
            if iappr != appr:
                continue
            hops = (ik - k) if appr == "eb" else (k - ik)
            if hops < 0 or hops > cfg.max_hops:
                continue
            act = (bin_end >= s0) & (bin_end < s1)
            closer = act & ((dist[:, j] < 0) | (hops < dist[:, j]))
            dist[closer, j] = hops
            since[closer, j] = (bin_end[closer] - s0) / 60.0
            if hops == 0:
                here[act, j] = 1.0
            rec = (bin_end >= s1) & (bin_end < s1 + cfg.recent_clear_min * 60)
            mins = (bin_end - s1) / 60.0
            upd = rec & ((cleared[:, j] < 0) | (mins < cleared[:, j]))
            cleared[upd, j] = mins[upd]
    return {"here": here, "dist": dist, "since_min": since, "cleared_min": cleared}


def features(Y, H, up, down, tod, origins, inc: dict | None) -> np.ndarray:
    """One row per (origin, detector), detector-major; uses data <= origin only."""
    T, n = Y.shape
    rows = []
    for j in range(n):
        cols = [Y[origins - lag, j] for lag in LAGS]
        for w in ROLL:
            cols.append(np.mean([Y[origins - k, j] for k in range(w)], axis=0))
        cols += [
            Y[origins, j] - Y[origins - 3, j],
            H[origins, j],
            H[origins, j] - H[origins - 3, j],
        ]
        for nb in (up[j], down[j]):
            if nb is None:
                cols += [np.full(len(origins), np.nan)] * 2
            else:
                cols += [Y[origins, nb], Y[origins, nb] - Y[origins - 3, nb]]
        ang = 2 * np.pi * tod[origins] / BINS_PER_DAY
        cols += [np.sin(ang), np.cos(ang)]
        if inc is not None:
            cols += [inc[k][origins, j] for k in ("here", "dist", "since_min", "cleared_min")]
        cols.append(np.full(len(origins), float(j)))
        rows.append(np.column_stack(cols))
    return np.vstack(rows)


class ExceedanceClassifier:
    def __init__(self, cfg: AlertConfig, threshold: float, h: int, incidents: bool) -> None:
        self.cfg, self.thr, self.h, self.incidents = cfg, threshold, h, incidents
        self.model = None

    def _X(self, ds: Dataset, origins, inc):
        return features(ds.Y, ds.H, ds.ctx["upstream"], ds.ctx["downstream"],
                        ds.ctx["time_of_day_bin"], origins,
                        inc if self.incidents else None)  # fmt: skip

    def fit(self, ds: Dataset, fit_end: int, inc: dict) -> None:
        from sklearn.ensemble import HistGradientBoostingClassifier

        origins = np.arange(MIN_HISTORY, fit_end - self.h)
        X = self._X(ds, origins, inc)
        y = np.concatenate([ds.Y[origins + self.h, j] > self.thr for j in range(ds.Y.shape[1])])
        cat = np.zeros(X.shape[1], bool)
        cat[-1] = True
        self.model = HistGradientBoostingClassifier(
            max_iter=self.cfg.max_iter, learning_rate=self.cfg.learning_rate,
            categorical_features=cat, random_state=self.cfg.seed,
        ).fit(X, y.astype(int))  # fmt: skip

    def predict_proba(self, ds: Dataset, origins, inc) -> np.ndarray:
        p = self.model.predict_proba(self._X(ds, origins, inc))[:, 1]
        return p.reshape(ds.Y.shape[1], len(origins)).T


# --------------------------------------------------------------- evaluate
def onsets_anticipated(prob, Y, origins, h, thr, level) -> dict[str, int]:
    """Jam onsets at origin + h (first bin above thr, not above it at the origin)."""
    tgt = origins + h
    onset = (Y[tgt] > thr) & (Y[tgt - 1] <= thr) & (Y[origins] <= thr)
    return {"onsets": int(onset.sum()), "anticipated": int((onset & (prob >= level)).sum())}


def evaluate_alerts(ds: Dataset, bcfg: BacktestConfig, manifests: list[dict], order: list[str],
                    cfg: AlertConfig) -> dict[str, Any]:  # fmt: skip
    h, thr = bcfg.horizon_bins, bcfg.alert_threshold
    inc = incident_arrays(ds.times, ds.detectors, manifests, order, cfg, bcfg.bin_min)
    base_cfg = BacktestConfig(**{**asdict(bcfg), "models": ("naive", "gbm"),
                                 "baselines": ("naive",)})  # fmt: skip
    res = rolling_origin(ds, base_cfg)
    origins, act = res["origins"], res["actual"]
    probs = {f"{m} (Gaussian)": alert_probabilities(res, m, thr) for m in ("naive", "gbm")}
    clfs = {"classifier, no incident flags": ExceedanceClassifier(cfg, thr, h, False),
            "classifier + incident flags": ExceedanceClassifier(cfg, thr, h, True)}  # fmt: skip
    days = origins // BINS_PER_DAY
    for name, clf in clfs.items():
        parts = []
        for d in np.unique(days):
            clf.fit(ds, int(d) * BINS_PER_DAY, inc)
            parts.append(clf.predict_proba(ds, origins[days == d], inc))
        probs[name] = np.vstack(parts)
    in_inc = (inc["dist"][origins + h] >= 0) | (inc["cleared_min"][origins + h] >= 0)
    out: dict[str, Any] = {"threshold": thr, "horizon_min": h * bcfg.bin_min,
                           "n_origins": int(len(origins)), "events": int((act > thr).sum()),
                           "events_during_incidents": int(((act > thr) & in_inc).sum()),
                           "config": asdict(cfg), "methods": {}}  # fmt: skip
    for name, p in probs.items():
        out["methods"][name] = {
            "scores": [alert_scores(p, act, thr, lv) for lv in cfg.levels],
            "onsets": [onsets_anticipated(p, ds.Y, origins, h, thr, lv) | {"level": lv}
                       for lv in cfg.levels],
        }  # fmt: skip
    return out


def report_md(out: dict[str, Any], disclaimer: str) -> str:
    lv = out["config"]["levels"]
    lines = [f"# Incident-aware bottleneck alerts (P(density > {out['threshold']:g} veh/km/lane "
             f"in {out['horizon_min']} min))", "", f"> **{disclaimer}**", "",
             f"{out['n_origins']} origins × detectors; {out['events']} events above the threshold "
             f"({out['events_during_incidents']} during or up to 30 min after a detected incident "
             "here or "
             "downstream in the same direction).",
             "", "| Method | Level | Precision | Recall | F1 | Alerts | Onsets anticipated |",
             "|---|---|---|---|---|---|---|"]  # fmt: skip
    for name, m in out["methods"].items():
        for s, o in zip(m["scores"], m["onsets"], strict=True):
            f = lambda x: "–" if x != x else f"{x:.2f}"  # noqa: E731 (NaN check)
            lines.append(
                f"| {name} | {s['level']:g} | {f(s['precision'])} | {f(s['recall'])} | "
                f"{s['F1']:.2f} | {s['alerts']} | {o['anticipated']}/{o['onsets']} |"
            )
    lines += ["", f"Levels: P ≥ {', '.join(f'{x:g}' for x in lv)}. Onsets: first bin above the "
              "threshold that was not above it at the origin (15 min earlier)."]  # fmt: skip
    return "\n".join(lines) + "\n"


def fit_final(ds: Dataset, bcfg: BacktestConfig, manifests: list[dict], order: list[str],
              cfg: AlertConfig):  # fmt: skip
    inc = incident_arrays(ds.times, ds.detectors, manifests, order, cfg, bcfg.bin_min)
    clf = ExceedanceClassifier(cfg, bcfg.alert_threshold, bcfg.horizon_bins, True)
    clf.fit(ds, len(ds.Y), inc)
    return clf


def main(argv: list[str] | None = None) -> None:
    import joblib

    from corridor_ai.common.registry import load_fixture
    from corridor_ai.forecasting.config import load_forecasting_config

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default="ai/configs/forecasting.yaml")
    ap.add_argument("--data", type=Path, required=True)
    args = ap.parse_args(argv)
    fcfg = load_forecasting_config(args.config)
    fixture = load_fixture(fcfg.scenario.fixture)
    bcfg = fcfg.backtest
    ds = load_dataset(args.data, bcfg, list(fixture.agents))
    mans = [json.loads(p.read_text("utf-8")) for p in sorted(args.data.glob("manifest_day*.json"))]
    cfg = AlertConfig()
    order = list(fixture.agents)
    out = evaluate_alerts(ds, bcfg, mans, order, cfg)
    dest = args.data / "alerts"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "alerts.json").write_text(json.dumps(out, indent=1, default=float), "utf-8")
    text = report_md(out, fixture.disclaimer)
    (dest / "summary.md").write_text(text, "utf-8")
    clf = fit_final(ds, bcfg, mans, order, cfg)
    joblib.dump({"model": clf.model, "detectors": ds.detectors, "threshold": bcfg.alert_threshold,
                 "horizon_bins": bcfg.horizon_bins, "bin_min": bcfg.bin_min,
                 "config": asdict(cfg), "trained_on": str(args.data)},
                dest / "clf_inc.joblib")  # fmt: skip
    print(text)
    print(f"-> {dest}")


if __name__ == "__main__":
    main()
