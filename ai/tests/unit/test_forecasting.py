"""TASK-303 forecasting: demand profile, models (no leakage), metrics, alerts, IZUM (no SUMO)."""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from corridor_ai.forecasting.backtest import (
    BacktestConfig,
    Dataset,
    alert_probabilities,
    alert_scores,
    evaluate,
    izum_day_ahead,
    metrics,
    neighbours,
)
from corridor_ai.forecasting.config import _build, load_forecasting_config
from corridor_ai.forecasting.izum_loader import calibration, clean_counts, daily_series
from corridor_ai.forecasting.models import BINS_PER_DAY, build_models, holt_winters_path
from corridor_ai.forecasting.scenario import (
    DAY_S,
    DemandProfile,
    ScenarioConfig,
    calibrated,
    day_multiplier,
    thinned_poisson,
)

ORDER = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"]


# ---------------------------------------------------------------- demand
def test_profile_has_two_peaks_and_quiet_night():
    p = DemandProfile()
    m = p.multiplier(np.arange(DAY_S))
    h = np.argmax(m[: 12 * 3600]) / 3600
    assert abs(h - p.am_peak_h) < 0.3
    assert abs(np.argmax(m[12 * 3600 :]) / 3600 + 12 - p.pm_peak_h) < 0.3
    assert m[3 * 3600] < 0.2 < m[int(p.am_peak_h * 3600)]


def test_thinned_poisson_rate():
    rng = np.random.default_rng(0)
    mult = np.full(36_000, 0.5)  # 10 h at half rate
    n = np.mean([len(thinned_poisson(rng, 360.0, mult)) for _ in range(30)])
    assert abs(n - 360 * 0.5 * 10) < 40  # ~1800 expected


def test_calibration_hits_the_tidal_ratio_and_dow():
    cfg = calibrated(ScenarioConfig(), (1, 1, 1, 1, 1, 0.9, 0.6), 0.96)
    p = cfg.profile
    ratio = p.multiplier(p.pm_peak_h * 3600) / p.multiplier(p.am_peak_h * 3600)
    assert abs(float(ratio) - 0.96) < 1e-3
    sunday = 6  # 2026-03-02 is a Monday
    rng = np.random.default_rng(1)
    noiseless = dataclasses.replace(cfg, day_noise_sigma=0.0, slot_noise_sigma=0.0)
    mon = day_multiplier(noiseless, 0, rng).mean()
    sun = day_multiplier(noiseless, sunday, rng).mean()
    assert abs(sun / mon - 0.6) < 1e-6


# ----------------------------------------------------------------- models
def _synthetic(days=9, n=3, seed=0, noise=0.5):
    rng = np.random.default_rng(seed)
    t = np.arange(days * BINS_PER_DAY)
    base = 10 + 8 * np.sin(2 * np.pi * t / BINS_PER_DAY)[:, None] * np.linspace(1, 1.5, n)
    return np.clip(base + rng.normal(0, noise, (len(t), n)), 0, None)


def _ctx(Y):
    T, n = Y.shape
    t = np.arange(T)
    return {"time_of_day_bin": t % BINS_PER_DAY, "day_of_week": (t // BINS_PER_DAY) % 7,
            "upstream": [None] + list(range(n - 1)), "downstream": list(range(1, n)) + [None],
            "halting": Y * 0.1}  # fmt: skip


@pytest.mark.parametrize("name", ["naive", "snaive_day", "snaive_week", "ets", "gbm"])
def test_no_leakage(name):
    """Forecasts at origin t must not change when everything after t is unknown."""
    Y = _synthetic()
    ctx = _ctx(Y)
    (m,) = build_models([name], 3)
    fit_end = 8 * BINS_PER_DAY
    m.fit(Y, fit_end, ctx)
    origins = np.arange(fit_end, fit_end + 60, 3)
    full = m.predict(Y, origins, ctx)
    for o in origins[::5]:
        Yc = Y.copy()
        Yc[o + 1 :] = np.nan
        cc = _ctx(Y)
        cc["halting"] = ctx["halting"].copy()
        cc["halting"][o + 1 :] = np.nan
        p = m.predict(Yc, np.array([o]), cc)
        np.testing.assert_allclose(p[0], full[origins == o][0])


def test_seasonal_naive_indices():
    Y = np.arange(3 * BINS_PER_DAY, dtype=float)[:, None]
    (m,) = build_models(["snaive_day"], 3)
    o = np.array([2 * BINS_PER_DAY + 10])
    assert m.predict(Y, o, {})[0, 0] == o[0] + 3 - BINS_PER_DAY


def test_ets_learns_a_pure_season():
    Y = _synthetic(days=6, noise=0.0)
    F = holt_winters_path(Y, np.full(3, 0.1), np.full(3, 0.1), BINS_PER_DAY, 3)
    idx = np.arange(2 * BINS_PER_DAY, len(Y) - 3)
    assert np.nanmax(np.abs(F[idx] - Y[idx + 3])) < 1e-6


# ---------------------------------------------------------------- metrics
def test_metrics_mape_excludes_small_actuals():
    m = metrics(np.array([1.0, 11.0]), np.array([0.1, 10.0]), eps=2.0, mase_scale=2.0)
    assert m["MAE"] == pytest.approx(0.95)
    assert m["MAPE_%"] == pytest.approx(10.0)  # only the second bin
    assert m["MASE"] == pytest.approx(0.475)


def test_alert_scores():
    prob = np.array([0.9, 0.9, 0.1, 0.6])
    act = np.array([50.0, 10.0, 50.0, 45.0])
    s = alert_scores(prob, act, thr=40, level=0.5)
    assert (s["precision"], s["recall"], s["events"], s["alerts"]) == (2 / 3, 2 / 3, 3, 3)


def test_alert_sigma_uses_only_previous_days():
    pred = np.array([[30.0], [30.0], [30.0], [30.0]])
    act = np.array([[30.0], [30.0], [70.0], [70.0]])
    res = {"pred": {"m": pred}, "actual": act, "day_of_origin": np.array([0, 0, 1, 1]),
           "insample_rmse": {"m": 1.0}}  # fmt: skip
    p = alert_probabilities(res, "m", thr=40)
    assert p[0, 0] < 1e-6  # day 0: sigma 1 (in-sample) -> P(y > 40 | 30) ~ 0
    assert p[2, 0] == pytest.approx(p[3, 0])  # day 1: sigma from day 0 only (= 0 -> floor)


def test_neighbours_follow_travel_direction():
    dets = ["lozan:eb", "lozan:wb", "montro:eb", "montro:wb", "basmane:eb"]
    up, down = neighbours(dets, ORDER)
    assert up[dets.index("montro:eb")] == dets.index("lozan:eb")
    assert down[dets.index("montro:eb")] == dets.index("basmane:eb")
    assert up[dets.index("lozan:wb")] == dets.index("montro:wb")
    assert down[dets.index("montro:wb")] == dets.index("lozan:wb")


def test_evaluate_end_to_end_on_synthetic_series():
    Y = _synthetic(days=10, n=3)
    times = pd.date_range("2026-03-02", periods=len(Y), freq="5min")
    dets = ["lozan:eb", "montro:eb", "basmane:eb"]
    up, down = neighbours(dets, ORDER)
    ctx = _ctx(Y) | {"upstream": up, "downstream": down}
    ds = Dataset(times, dets, Y, Y * 0.1, ctx)
    cfg = BacktestConfig(train_days=8, alert_threshold=17.0)
    out = evaluate(ds, cfg)
    assert out["test_days"] == 2 and out["best_model"] in ("ets", "gbm")
    assert out["pooled"]["ets"]["MAE"] < out["pooled"]["naive"]["MAE"]
    assert set(out["alerts"]) == set(cfg.models)


# ------------------------------------------------------------------ IZUM
def _izum_raw(weeks=8, stray=True):
    rows = []
    for d in pd.date_range("2025-01-06", periods=7 * weeks):  # starts on a Monday
        f = 0.6 if d.weekday() == 6 else 1.0
        rows.append(
            (d, "Anadolu Caddesi", "Konak Merkez", "07:00:00", "08:00:00", int(3000 * f), 0)
        )
        rows.append((d, "Anadolu Caddesi", "Karşıyaka", "18:00:00", "19:00:00", int(2880 * f), 0))
        if stray:  # a few AM counts of the outbound direction (as in the real file)
            rows.append((d, "Anadolu Caddesi", "Karşıyaka", "08:15:00", "08:30:00", int(10 * f), 0))
    return pd.DataFrame(rows, columns=["TARIH", "ANA_ARTER_ADI", "ISTIKAMET", "BASLAMA", "BITIS",
                                       "ARAC_SAYISI", "EK_SERIT"])  # fmt: skip


def _izum_long():
    """32 weeks; the stray AM rows only in the first 8 weeks (56 rows < 100 -> ignored)."""
    first = _izum_raw(8, stray=True)
    rest = _izum_raw(24, stray=False).assign(TARIH=lambda x: x["TARIH"] + pd.Timedelta(weeks=8))
    return pd.concat([first, rest], ignore_index=True)


def test_izum_clean_and_calibration():
    df = clean_counts(_izum_long())
    assert df.loc[df["window"] == "08:15-08:30", "veh_per_h"].iloc[0] == 40  # 10 per 15 min
    cal = calibration(df)
    assert cal.dow_factors[6] == pytest.approx(0.6, abs=0.01)
    assert cal.dow_factors[0] == pytest.approx(1.0, abs=0.01)
    # outbound PM peak / inbound AM peak; the 56 stray AM rows (< 100) are ignored
    assert cal.per_artery == {"Anadolu Caddesi": pytest.approx(0.96, abs=0.001)}


def test_izum_daily_series_and_day_ahead():
    wide = daily_series(clean_counts(_izum_long()), min_days=100)
    assert wide.shape[1] == 2  # the stray series (56 days) is dropped
    out = izum_day_ahead(wide, test_days=56, refit_every=28)
    assert out["pooled"]["snaive_week"]["MAE"] < out["pooled"]["naive"]["MAE"]


# ----------------------------------------------------------------- config
def test_config_loads_and_rejects_unknown_keys():
    cfg = load_forecasting_config("ai/configs/forecasting.yaml")
    assert cfg.backtest.horizon_bins * cfg.backtest.bin_min == 15
    assert cfg.scenario.days > cfg.backtest.train_days
    with pytest.raises(ValueError, match="unknown"):
        _build(BacktestConfig, {"horizon": 3})


def test_mae_change_has_an_interval_that_knows_when_nothing_changed():
    from corridor_ai.forecasting.backtest import mae_change

    rng = np.random.default_rng(1)
    day, act = np.arange(364), rng.normal(1000, 50, 364)
    base, good = act + rng.normal(0, 100, 364), act + rng.normal(0, 20, 364)
    better = mae_change(act, good, base, day)
    assert better["mae_change_pct"] < -60 and better["ci95"][1] < 0 and better["weeks"] == 52
    same = mae_change(act, act + rng.normal(0, 100, 364), base, day)
    assert same["ci95"][0] < 0 < same["ci95"][1]
