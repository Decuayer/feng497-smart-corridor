"""End-to-end demo: rendering is labelled and complete (no SUMO)."""

from __future__ import annotations

from corridor_ai.demo import BANNER, DemoConfig, render


def _res():
    sig = {"mean_travel_time_s": 200.0, "mean_waiting_time_s": 20.0, "safety_violations": 0.0,
           "drift_mismatches": 0.0}  # fmt: skip
    ev = {"ev_median_s": 600.0, "safety_violations": 0.0, "drift_mismatches": 0.0}
    alerts = [{"intersection_id": "lozan", "severity": "critical", "time_range": "08:00-08:15",
               "fact_ids": ["F2"], "text": f"Alert {k} [F2]."} for k in range(7)]  # fmt: skip
    return {
        "signal": {"fixed_time": sig | {"mean_waiting_time_s": 100.0}, "webster": sig,
                   "webster_s1500": sig | {"mean_waiting_time_s": 19.0}},
        "ev": {"fixed_time": {"base": ev, "pre": ev | {"ev_median_s": 300.0}}},
        "forecast": {"source": "test", "best": "gbm", "success": True,
                     "pooled": {"naive": {"MAE": 2.0, "RMSE": 3.0, "MAPE_%": 20.0},
                                "gbm": {"MAE": 1.5, "RMSE": 2.5, "MAPE_%": 15.0}},
                     "peak": {"gbm": {"MAE": 3.0}},
                     "alerts": {"events": 54, "rows": {"Incident-aware classifier": {
                         "precision": 0.7, "recall": 0.3, "F1": 0.42}}}},
        "briefing": {"provider": "template", "model": "", "window": ("08:00", "09:30"),
                     "n_events": 10, "injected": ["accident at Lozan 08:00-08:15"],
                     "latency_s": 0.0, "ungrounded": 0, "incidents": "1/1",
                     "forecast_alerts": {"n": 3, "verified": 2, "checkable": 2, "reported": 3},
                     "briefing": {"summary": "Summary [F1].", "alerts": alerts}},
        "generated": "2026-11-30 12:00", "runtime_s": 12.0,
    }  # fmt: skip


def test_render_is_labelled_and_short():
    text = render(_res(), DemoConfig())
    assert BANNER in text and "not the real digital twin" in text
    assert "| Webster (s = 1800, assumed) | 200 s | 20.0 s (−80 %) | 0 |" in text
    assert "| Webster (s = 1500, best in sweep) | 200 s | 19.0 s (−81 %) | 0 |" in text
    assert "| Incident-aware classifier | 0.70 | 0.30 | 0.42 |" in text
    assert "forecast alerts in this log: 3 (2 of 2 checkable" in text
    assert "600 s → 300 s | **50 %**" in text
    assert "**Gradient boosting**" in text and "25 % lower MAE than naive" in text
    assert "0 ungrounded items" in text and "… 1 more alerts" in text
    assert len(text.splitlines()) < 60


def test_render_skips_missing_sections():
    res = _res() | {"forecast": None, "ev": {}}
    text = render(res, DemoConfig())
    assert "Emergency green corridor" not in text and "density forecast" not in text
    assert "Operator briefing" in text
