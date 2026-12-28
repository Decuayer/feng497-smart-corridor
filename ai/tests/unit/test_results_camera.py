"""Camera sessions in results v1.0: read from the scenario's calibration.json, no SUMO."""

import json

from corridor_ai.reporting.results_v1_0 import camera_sessions


def _calibration(tmp_path, name):
    d = tmp_path / name
    d.mkdir()
    rows = [
        {"seed": s, "edge": e, "bin": b, "model_vph": m, "geh_target": g}
        for s in (1000, 1001)
        for b in (0, 1)
        for e, m, g in (("a", 100.0, 1.0), ("b", 900.0, 20.0))
    ]
    (d / "calibration.json").write_text(
        json.dumps(
            {
                "session": "20261218T0900Z_midday",
                "start_local": "2026-12-18T12:00+03:00",
                "filled_bins": [1],
                "seeds": [1000, 1001],
                "geh_share_below_5_vs_target": 0.5,
                "share_of_entering_demand_observed": 0.1,
                "edges": {"a": {"measured_mean_vph": 110.0}, "b": {"measured_mean_vph": 300.0}},
                "rows": rows,
            }
        )
    )


def test_camera_sessions_per_edge(tmp_path):
    _calibration(tmp_path, "camera_calibrated_20261218_midday")
    out = camera_sessions(["am_peak", "camera_calibrated_20261218_midday"], root=tmp_path)
    assert len(out) == 1
    c = out[0]
    assert c["bins"] == 2 and c["filled_bins"] == [1]
    assert c["edges"]["a"] == {
        "measured_mean_vph": 110.0,
        "model_mean_vph": 100.0,
        "geh_below_5": 4,
        "bins": 4,
    }
    assert c["edges"]["b"]["geh_below_5"] == 0


def test_camera_sessions_skips_missing(tmp_path):
    assert camera_sessions(["camera_calibrated_20261219_x", "base_1.0"], root=tmp_path) == []
