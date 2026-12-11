"""Table helpers shared by the sections of the results report."""

# ruff: noqa: E501  (bilingual report prose and header tables; splitting hurts reading)

from __future__ import annotations

import numpy as np
import pandas as pd

from corridor_ai.reporting.data import FIX_SHORT, ci95, compare, name
from corridor_ai.reporting.doc import Col, fmt_p

PH = ("Relative result on a placeholder fixture, not the real digital twin.",
      "Yer tutucu (placeholder) fikstürde göreli sonuç; gerçek dijital ikiz değildir.")  # fmt: skip
METRICS = [  # key, header, fmt, best
    ("mean_waiting_time_s", "Mean waiting (s/veh)", "{:.1f}", "min"),
    ("mean_travel_time_s", "Travel time (s/veh)", "{:.1f}", "min"),
    ("mean_time_loss_s", "Time loss (s/veh)", "{:.1f}", "min"),
    ("mean_stops", "Stops (per veh)", "{:.2f}", "min"),
    ("co2_g_per_km", "CO₂ (g/km)", "{:.1f}", "min"),
    ("arrived", "Completed trips (veh)", "{:.0f}", "max"),
    ("unfinished", "Unfinished (veh)", "{:.0f}", "min"),
    ("teleports", "Teleports (veh)", "{:.1f}", "min"),
]


def metric_rows(df: pd.DataFrame, controllers: list[str], scales=None) -> list[dict]:
    rows = []
    for fx in [f for f in FIX_SHORT if f in set(df.fixture)]:
        for sc in scales or sorted(set(df.scale)):
            for c in controllers:
                s = df[(df.fixture == fx) & np.isclose(df.scale, sc) & (df.controller == c)]
                if s.empty:
                    continue
                r = {"fixture": fx, "scale": sc, "controller": c, "Controller": name(c),
                     "group": f"{fx}@{sc}", "n": len(s)}  # fmt: skip
                for k, *_ in METRICS:
                    if k in s:
                        r[k], r[k + "_ci"] = float(s[k].mean()), ci95(s[k])
                rows.append(r)
    return rows


def metric_cols(with_fixture=True, keys=None) -> list[Col]:
    cols = [Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]])] if with_fixture else []
    cols += [Col("scale", "Demand", "{:.1f}"), Col("Controller", "Controller")]
    for k, h, f, b in METRICS:
        if keys is None or k in keys:
            cols.append(Col(k, h, f, b, ci=k + "_ci"))
    return cols


def sig_rows(df: pd.DataFrame, ctrls: list[str], bases: list[str]) -> list[dict]:
    rows = []
    for fx in [f for f in FIX_SHORT if f in set(df.fixture)]:
        for sc in sorted(set(df.scale)):
            s = df[(df.fixture == fx) & np.isclose(df.scale, sc)]
            for base in bases:
                for c in ctrls:
                    if c == base or c not in set(s.controller) or base not in set(s.controller):
                        continue
                    w = compare(s, c, base, "mean_waiting_time_s")
                    t = compare(s, c, base, "mean_travel_time_s")
                    rows.append({"fixture": fx, "scale": sc, "controller": c,
                                 "Controller": name(c), "vs": name(base),
                                 "dw": w["delta_pct"], "pw": w["p"], "ww": w["wins"],
                                 "dt": t["delta_pct"], "pt": t["p"], "wt": t["wins"],
                                 "n": w["n"]})  # fmt: skip
    return rows


SIG_COLS = [
    Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
    Col("scale", "Demand", "{:.1f}"),
    Col("Controller", "Controller"),
    Col("vs", "vs"),
    Col("dw", "Δ waiting (%)", lambda r: f"{r['dw']:+.1f}" + ("*" if r["pw"] < 0.05 else "")),
    Col("pw", "p (waiting)", lambda r: fmt_p(r["pw"])),
    Col("ww", "Seeds won (waiting)", lambda r: f"{r['ww']}/{r['n']}"),
    Col("dt", "Δ travel (%)", lambda r: f"{r['dt']:+.1f}" + ("*" if r["pt"] < 0.05 else "")),
    Col("pt", "p (travel)", lambda r: fmt_p(r["pt"])),
    Col("wt", "Seeds won (travel)", lambda r: f"{r['wt']}/{r['n']}"),
]
