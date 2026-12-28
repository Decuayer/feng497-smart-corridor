"""Results report helpers: statistics, CSV reading, 302 KPIs and table rendering (no SUMO)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from corridor_ai.reporting.data import (
    ci95,
    compare,
    corridor_row,
    load_corridor,
    pct,
    read_csv,
    wilcoxon_p,
)
from corridor_ai.reporting.doc import Col, Doc, Table, fmt_p
from corridor_ai.reporting.v1 import ippo_rows, stall_rows


def test_pct_and_ci95():
    assert pct(100.0, 80.0) == pytest.approx(-20.0)
    assert math.isnan(pct(0.0, 5.0))
    assert math.isnan(ci95([1.0]))
    # t(0.975, 3) * sd / sqrt(4) for [1, 2, 3, 4]
    assert ci95([1, 2, 3, 4]) == pytest.approx(3.182446 * np.std([1, 2, 3, 4], ddof=1) / 2,
                                               rel=1e-5)  # fmt: skip


def test_wilcoxon_identical_is_nan_and_min_p_with_10_pairs():
    x = np.arange(10, dtype=float)
    assert math.isnan(wilcoxon_p(x, x))
    assert wilcoxon_p(x, x + 1) == pytest.approx(0.001953125)


def test_compare_pairs_by_scale_and_seed():
    rows = []
    for seed in range(10):
        rows.append({"controller": "base", "scale": 1.0, "seed": seed, "w": 10.0 + seed})
        rows.append({"controller": "new", "scale": 1.0, "seed": seed, "w": 8.0 + seed})
    r = compare(pd.DataFrame(rows), "new", "base", "w")
    assert r["n"] == 10 and r["wins"] == 10
    assert r["delta_pct"] == pytest.approx(100 * (12.5 - 14.5) / 14.5)
    assert r["p"] < 0.01


def test_read_csv_keeps_hash_inside_values(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("# disclaimer line\ntls,v\ncluster_1_#6more,3\nplain,4\n", "utf-8")
    df = read_csv(p)
    assert list(df.tls) == ["cluster_1_#6more", "plain"]
    assert list(df.v) == [3, 4]


def _corridor(tmp_path):
    ev, runs, rec = [], [], []
    for seed in (1, 2):
        for pre in (False, True):
            run = "preempt" if pre else "base"
            for k in range(3):
                ev.append({"controller": "fixed_time", "scale": 1.0, "seed": seed, "run": run,
                           "duration_s": (100.0 if pre else 200.0) + k})  # fmt: skip
            runs.append(
                {
                    "controller": "fixed_time",
                    "scale": 1.0,
                    "seed": seed,
                    "preempt": pre,
                    "evs": 3,
                    "evs_arrived": 2 if (pre and seed == 2) else 3,
                    "non_ev_travel_s": 110.0 if pre else 100.0,
                    "non_ev_waiting_s": 20.0,
                    "safety_violations": 0,
                    "drift": 0,
                }
            )
    for v in (60.0, 200.0, None):
        rec.append({"controller": "fixed_time", "scale": 1.0, "seed": 1, "recovery_s": v})
    for name, rows in (("ev_trips", ev), ("runs", runs), ("recoveries", rec)):
        with open(tmp_path / f"{name}.csv", "w", encoding="utf-8") as fh:
            fh.write("# Fixture: test. Placeholder.\n")
            pd.DataFrame(rows).to_csv(fh, index=False)
    return load_corridor(tmp_path)


def test_corridor_row_kpis(tmp_path):
    r = corridor_row(_corridor(tmp_path), ["fixed_time"], 1.0)
    assert r["base_median_s"] == 201.0 and r["pre_median_s"] == 101.0
    assert r["improvement_median_pct"] == pytest.approx(100 * (1 - 101 / 201))
    assert r["meets_50"] is False  # 49.75 % is just below the target
    # gridlocked = not every EV arrived; induced = only in the preemption run
    assert (r["gridlocked_base"], r["gridlocked_pre"], r["induced_gridlocks"]) == (0, 1, 1)
    assert r["releases"] == 3 and r["recovered_le_180"] == 1 and r["censored"] == 1
    assert r["non_ev_travel_delta_pct"] == pytest.approx(10.0)
    assert r["runs"] == 4 and r["safety_violations"] == 0


def _doc(tmp_path, rows, group=None):
    doc = Doc(tmp_path / "out", tmp_path / "tr" / "R.md")
    t = Table("T1", ("Title", "Başlık"), ("how", "nasıl"), ("what", "ne"), ["src"], rows,
              [Col("c", "Controller"), Col("w", "Mean waiting (s/veh)", "{:.1f}", "min", ci="e")],
              group=group)  # fmt: skip
    doc.table(t)
    return doc


def test_table_bolds_best_and_skips_reference_rows(tmp_path):
    rows = [{"c": "A", "w": 10.0, "e": 1.0}, {"c": "B", "w": 5.0, "e": 0.5},
            {"c": "ref", "w": 1.0, "e": 0.1, "_nobold": True}]  # fmt: skip
    md = _doc(tmp_path, rows).render(0, "figures/")
    assert "| B | **5.0 ± 0.5** |" in md
    assert "| ref | 1.0 ± 0.1 |" in md
    assert "*How to read:* how" in md and "`tables/T1.csv`" in md


def test_table_no_bold_when_all_equal_and_turkish_headers(tmp_path):
    rows = [{"c": "A", "w": 0.0, "e": 0.0}, {"c": "B", "w": 0.0, "e": 0.0}]
    doc = _doc(tmp_path, rows)
    assert "**" not in doc.render(0, "f/").split("\n", 3)[3]
    tr = doc.render(1, "f/")
    assert "Kontrolcü" in tr and "Ort. bekleme (sn/araç)" in tr and "*Nasıl okunur:* nasıl" in tr


def test_write_csv_drops_private_keys_and_writes_both_languages(tmp_path):
    doc = _doc(tmp_path, [{"c": "A", "w": 1.0, "e": 0.1, "_nobold": True}])
    doc.write()
    csv = (tmp_path / "out" / "tables" / "T1.csv").read_text("utf-8")
    assert csv.startswith("# Title. Relative results on placeholder fixtures")
    assert "_nobold" not in csv
    assert (tmp_path / "out" / "REPORT.md").exists() and (tmp_path / "tr" / "R.md").exists()


def test_stall_rows_share_of_stopped_updates_per_demand_bin():
    ep = pd.DataFrame({"scale": [0.9, 1.0, 1.1, 1.15, 1.2]})
    ep["approx_kl"] = [1e-3, 1e-5, 1e-3, 0.0, 1e-3]
    ep["value_loss"], ep["sim_teleports"] = 1.0, [0, 2, 4, 10, 20]
    rows = {r["Demand bin"]: r for r in stall_rows({"net": ep})}
    assert [r["Episodes"] for r in rows.values()] == [1, 2, 2]
    assert [r["kl"] for r in rows.values()] == [0.0, 50.0, 50.0]
    assert rows["> 1.15"]["tp"] == 15.0


def test_ippo_rows_use_the_policy_of_each_network():
    def results(ippo, wait):
        rows = [(c, s, w + s) for s in range(10) for c, w in (("fixed_time", 50.0), (ippo, wait))]
        df = pd.DataFrame(rows, columns=["controller", "seed", "mean_waiting_time_s"])
        return df.assign(scale=1.0, teleports=0)

    old, new = ippo_rows(results("ippo1h_mean", 60.0), results("ippo_mean", 40.0))
    assert (old["ww"], new["ww"]) == (0, 10)
    assert old["dw"] > 0 > new["dw"]


def test_fmt_p():
    assert fmt_p(float("nan")) == "–"
    assert fmt_p(0.001953125) == "0.0020"
    assert fmt_p(2e-9) == "2.0e-09"
