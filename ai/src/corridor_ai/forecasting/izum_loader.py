"""IZUM main-artery vehicle counts: loading, calibration factors, day-ahead series.

Source: İzmir Metropolitan Municipality open data,
``izbb-izum-anaarter-arac-sayim-guncel.xlsx``. It is not committed; the path
comes from ``IZUM_COUNTS_PATH`` or the forecasting config (see data/README.md).

**Limitation (stated explicitly).** The counts only cover peak windows
(07:00-09:30 and 17:00-20:00) of 15-60 min, on 3 arteries (Anadolu Cd.,
Cumhuriyet Blv., Yeşildere Cd.). They do not cover all six pilot
intersections, and there are **no consecutive 15-min windows** (at most one
15-min window per day and series). A direct 15-min-ahead backtest on IZUM is
therefore impossible. IZUM is used for:

* calibration of the simulated demand: day-of-week factors and the **tidal
  peak ratio** (``calibration``). Each direction is counted in one peak only:
  inbound (towards Konak) in the morning, outbound in the evening. So the
  ratio compares the outbound evening peak with the inbound morning peak of
  the same artery;
* a supplementary **day-ahead** backtest of peak-window counts
  (``daily_series``; see backtest.py).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["TARIH", "ANA_ARTER_ADI", "ISTIKAMET", "BASLAMA", "BITIS", "ARAC_SAYISI", "EK_SERIT"]
AM_WINDOW_H = (7.0, 9.5)
PM_WINDOW_H = (17.0, 20.0)


def counts_path(configured: str | None = None) -> Path:
    p = os.environ.get("IZUM_COUNTS_PATH") or configured
    if not p:
        raise FileNotFoundError(
            "IZUM counts not configured: set IZUM_COUNTS_PATH (see .env.example, data/README.md)"
        )
    return Path(p)


def _minutes(t) -> int:
    h, m, *_ = (int(x) for x in str(t).split(":"))
    return h * 60 + m


def load_counts(path: str | Path) -> pd.DataFrame:
    """Cleaned counts: one row per (date, artery, direction, window) with veh/h."""
    raw = pd.read_excel(path) if str(path).endswith(".xlsx") else pd.read_csv(path)
    missing = [c for c in COLUMNS if c not in raw.columns]
    if missing:
        raise ValueError(f"IZUM file lacks columns {missing}")
    return clean_counts(raw)


def clean_counts(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw[COLUMNS].copy()
    df["date"] = pd.to_datetime(df["TARIH"]).dt.normalize()
    df["start_min"] = df["BASLAMA"].map(_minutes)
    df["end_min"] = df["BITIS"].map(_minutes)
    df["window_min"] = df["end_min"] - df["start_min"]
    df = df[(df["window_min"] > 0) & (df["ARAC_SAYISI"] > 0)]
    df["veh_per_h"] = df["ARAC_SAYISI"] * 60.0 / df["window_min"]
    df["series"] = df["ANA_ARTER_ADI"].str.strip() + " → " + df["ISTIKAMET"].str.strip()
    df["window"] = df["BASLAMA"].astype(str).str[:5] + "-" + df["BITIS"].astype(str).str[:5]
    df["dow"] = df["date"].dt.day_of_week
    h = df["start_min"] / 60.0
    df["period"] = np.where((h >= AM_WINDOW_H[0]) & (h < AM_WINDOW_H[1]), "am",
                            np.where((h >= PM_WINDOW_H[0]) & (h < PM_WINDOW_H[1]), "pm",
                                     "other"))  # fmt: skip
    return df.reset_index(drop=True)


@dataclass(frozen=True)
class Calibration:
    dow_factors: tuple[float, ...]  # Mon..Sun, mean 1 over weekdays Mon-Fri
    tidal_peak_ratio: float  # outbound PM peak / inbound AM peak, mean over arteries
    per_artery: dict[str, float]
    n_rows: int
    date_range: tuple[str, str]


def calibration(df: pd.DataFrame) -> Calibration:
    """Day-of-week factors and PM/AM ratio, normalised per series and window.

    Normalising by each (series, window) mean removes the effect of which
    arteries and windows were counted on which days.
    """
    key = ["series", "window"]
    rel = df["veh_per_h"] / df.groupby(key)["veh_per_h"].transform("mean")
    by_dow = rel.groupby(df["dow"]).mean().reindex(range(7))
    weekday_mean = by_dow.loc[0:4].mean()
    dow = tuple(round(float(v / weekday_mean), 3) for v in by_dow)
    # tidal ratio: per artery, PM series (outbound) vs AM series (inbound); series with
    # fewer than min_rows rows in a period are ignored (e.g. 12 stray AM rows)
    min_rows = 100
    artery = df["ANA_ARTER_ADI"].str.strip()
    per = {}
    for a in sorted(artery.unique()):
        sub = df[artery == a]
        g = sub.groupby(["series", "period"])["veh_per_h"].agg(["size", "mean"])
        g = g[g["size"] >= min_rows]
        am = g.xs("am", level="period")["mean"] if "am" in g.index.get_level_values(1) else None
        pm = g.xs("pm", level="period")["mean"] if "pm" in g.index.get_level_values(1) else None
        if am is not None and pm is not None and len(am) and len(pm):
            per[a] = round(float(pm.mean() / am.mean()), 3)
    ratio = round(float(np.mean(list(per.values()))), 3) if per else float("nan")
    return Calibration(
        dow,
        ratio,
        per,
        len(df),
        (df["date"].min().date().isoformat(), df["date"].max().date().isoformat()),
    )


def daily_series(df: pd.DataFrame, min_days: int = 200) -> pd.DataFrame:
    """Daily peak-window counts per (series, window) with at least ``min_days`` days.

    Returns a wide frame (date index x "series | window" columns, veh/h; NaN on
    days without a count). This is used for the supplementary day-ahead backtest.
    """
    df = df.copy()
    df["key"] = df["series"] + " | " + df["window"]
    n = df.groupby("key")["date"].nunique()
    keep = n[n >= min_days].index
    wide = (df[df["key"].isin(keep)].groupby(["date", "key"])["veh_per_h"].mean()
            .unstack("key").sort_index())  # fmt: skip
    full = pd.date_range(wide.index.min(), wide.index.max(), freq="D")
    return wide.reindex(full)
