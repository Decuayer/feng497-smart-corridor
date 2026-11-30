"""TASK-303 multi-day scenario: one simulated day in SUMO (about 20 s)."""

from __future__ import annotations

import pandas as pd
import pytest

from corridor_ai.forecasting.scenario import ScenarioConfig, run_day

pytestmark = pytest.mark.sumo


def test_one_day_is_complete_safe_and_shows_the_incident(tmp_path):
    cfg = ScenarioConfig(incidents_per_day=1.0)
    man = run_day(cfg, 0, tmp_path)
    assert man["safety_violations"] == 0 and man["drift_mismatches"] == 0
    assert man["synthetic"] is True and man["incidents"]
    df = pd.read_csv(tmp_path / "density_day00.csv.gz", parse_dates=["time"])
    assert df["detector_id"].nunique() == 24  # 6 lights x 4 approaches
    assert df.groupby("detector_id").size().min() == 1440  # every minute of the day
    inc = man["incidents"][0]
    s = df[df["detector_id"] == inc["detector_id"]].set_index("time")["density"]
    start, end = pd.Timestamp(inc["start"]), pd.Timestamp(inc["end"])
    before = s[start - pd.Timedelta(minutes=30) : start].mean()
    during = s[start + pd.Timedelta(minutes=5) : end].mean()
    assert during > 1.5 * before  # the lane closure builds a queue on its approach
