"""Webster saturation-flow sweep: summary maths and the parameter override (no SUMO)."""

from __future__ import annotations

import dataclasses

from corridor_ai.common.config import load_experiment_config
from corridor_ai.common.registry import load_fixture
from corridor_ai.control.webster import WebsterParams, webster_plan
from corridor_ai.control.webster_sensitivity import summarise
from corridor_ai.sim.tls_model import load_tls_models


def test_higher_saturation_flow_gives_a_shorter_cycle():
    model = load_tls_models(str(load_fixture("toy_corridor").net))["J1"]
    flows = {ln: 500.0 for ln in model.incoming_lanes}
    limits = load_experiment_config().limits
    base = WebsterParams.from_config()
    c = [webster_plan(model, flows, limits, dataclasses.replace(base, saturation_flow_vphpl=s))[1]
         ["C_s"] for s in (1500.0, 1900.0)]  # fmt: skip
    assert c[0] > c[1]


def _rows(fx, scale, ctrl, waits, **extra):
    return [{"fixture": fx, "scale": scale, "controller": ctrl, "seed": 1000 + k,
             "mean_waiting_time_s": w, "mean_travel_time_s": 100.0, **extra}
            for k, w in enumerate(waits)]  # fmt: skip


def test_summary_picks_best_flow_and_compares_dqn():
    fx, sc = "toy_corridor", 1.0
    rows = []
    for s, base in ((1500.0, 20.0), (1800.0, 15.0), (1900.0, 16.0)):
        rows += _rows(fx, sc, f"webster_s{s:g}", [base + 0.1 * k for k in range(10)],
                      saturation_flow=s, mean_cycle_s=30.0, safety_violations=0.0,
                      drift_mismatches=0.0)  # fmt: skip
    refs = {fx: _rows(fx, sc, "fixed_time", [100.0 + k for k in range(10)])
            + _rows(fx, sc, "dqn_s0", [14.0 + 0.1 * k for k in range(10)])
            + _rows(fx, sc, "webster", [15.0 + 0.1 * k for k in range(10)])}  # fmt: skip
    text, best = summarise(rows, refs, (1500.0, 1800.0, 1900.0), {fx: (sc,)})
    b = best["toy_corridor@1"]
    assert b["best_s"] == 1800.0 and b["repro_max_abs_diff_s"] < 1e-9
    assert b["dqn_vs_best_pct"] < 0 and b["dqn_vs_best_p"] < 0.01
    assert "1800 (current)" in text and "not the real digital twin" in text
