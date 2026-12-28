"""Report v0.3 helpers for the 302 rerun on v1: matched pairs only (no SUMO, no ai/runs)."""

from __future__ import annotations

import pandas as pd
import pytest

from corridor_ai.reporting import v1b

SEEDS = range(1000, 1010)


def _data(base_s=500.0, pre_s=300.0, drop=(), base_shift=None) -> dict[str, pd.DataFrame]:
    """Synthetic 302 output for DQN (3 policies) x 10 seeds, 2 EVs per run.

    ``drop``: (policy, seed, run) whose run is missing (as after a SUMO crash);
    ``base_shift``: {(policy, seed): seconds} added to that baseline run."""
    ev, runs, rec = [], [], []
    for pol in v1b.GROUPS["dqn"]:
        for seed in SEEDS:
            for pre in (False, True):
                run = "preempt" if pre else "base"
                if (pol, seed, run) in drop:
                    continue
                d = pre_s if pre else base_s + (base_shift or {}).get((pol, seed), 0.0)
                for k in range(2):
                    ev.append({"controller": pol, "scale": 1.0, "seed": seed, "run": run,
                               "duration_s": d + k})  # fmt: skip
                runs.append({"controller": pol, "scale": 1.0, "seed": seed, "preempt": pre,
                             "gridlocked": False, "non_ev_travel_s": 100.0,
                             "non_ev_waiting_s": 20.0, "safety_violations": 0,
                             "drift": 0})  # fmt: skip
                if pre:
                    rec.append({"controller": pol, "scale": 1.0, "seed": seed,
                                "intersection_id": "lozan", "recovery_s": 60.0})  # fmt: skip
                    rec.append({"controller": pol, "scale": 1.0, "seed": seed,
                                "intersection_id": "GS_14456560", "recovery_s": 400.0})  # fmt: skip
    return {"ev_trips": pd.DataFrame(ev), "runs": pd.DataFrame(runs),
            "recoveries": pd.DataFrame(rec)}  # fmt: skip


def test_row_302_uses_matched_pairs_and_tests_over_scenario_seeds():
    # a crash in the preemption run of one pair: its baseline run must not count either
    d = _data(drop={("dqn_s0", 1000, "preempt")}, base_shift={("dqn_s0", 1000): 1000.0})
    r = v1b.row_302(d, "dqn", 1.0)
    assert r["pairs"] == 29 and r["evs"] == 58
    assert r["base_median_s"] == pytest.approx(500.5)  # the unmatched 1500 s run is excluded
    assert r["improvement_median_pct"] == pytest.approx(100 * (1 - 300.5 / 500.5))
    assert r["scenario_seeds"] == 10  # three policies per seed are one sample
    assert r["p"] == pytest.approx(0.001953125)  # smallest p with 10 samples
    # recovery: every pre-cleared light vs the six pilots only
    assert r["recovered_share_pct"] == pytest.approx(50.0)
    assert r["recovered_six_pct"] == pytest.approx(100.0)


def test_missing_rows_count_lost_pairs():
    d = _data(drop={("dqn_s1", 1003, "base"), ("dqn_s2", 1007, "preempt")})
    D = {(v, li): d for v in v1b.VARIANTS for li in v1b.LIGHTS}
    rows = [r for r in v1b.missing_rows(D) if r["label"] == "dqn" and r["scale"] == 1.0]
    assert {(r["expected"], r["present"], r["missing"]) for r in rows} == {(30, 28, 2)}
    assert rows[0]["lost"] == "dqn_s1 1003, dqn_s2 1007"


def test_extension_drops_pairs_whose_baseline_differs():
    six = _data(pre_s=450.0)
    cor = _data(pre_s=350.0, base_shift={("dqn_s2", 1004): 12.0},
                drop={("dqn_s0", 1001, "base")})  # fmt: skip
    D = {(v, "six"): six for v in v1b.VARIANTS} | {(v, "corridor"): cor for v in v1b.VARIANTS}
    r = next(x for x in v1b.extension_rows(D) if x["label"] == "dqn" and x["scale"] == 1.0)
    assert r["pairs"] == 28 and r["base_differs"] == 1  # one lost in corridor, one differing
    assert r["six_imp"] == pytest.approx(100 * (1 - 450.5 / 500.5))
    assert r["cor_imp"] == pytest.approx(100 * (1 - 350.5 / 500.5))
    assert r["gain_pp"] == pytest.approx(20.0, abs=0.1)
    assert r["wins"] == r["n"] == 10
