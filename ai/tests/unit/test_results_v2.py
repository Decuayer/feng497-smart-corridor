"""Numbers of results v2.0 from run rows (made-up rows, no SUMO)."""

import json

import pytest

from corridor_ai.congestion import stats as S
from corridor_ai.congestion.evaluate import portfolio
from corridor_ai.reporting import results_v2_0 as R
from corridor_ai.reporting import results_v3_0 as V3

SEEDS = tuple(range(1000, 1012))


def _ev(strategy, tag, seed, time_s):
    trips = {f"ev{i}": {"time_s": time_s + i + seed % 3, "arrived": True} for i in range(4)}
    return {"scenario": "pm", "strategy": strategy, "tag": tag, "seed": seed, "scale": 1.0,
            "ev": {"trips": trips}}  # fmt: skip


def test_a_failed_run_a_gap_or_a_foreign_seed_stops_the_build(tmp_path):
    f = tmp_path / "runs.jsonl"
    row = {"scenario": "pm", "strategy": "b0", "scale": 1.0}

    def write(rows):
        f.write_text("\n".join(json.dumps(r) for r in rows))

    full = [{**row, "seed": s} for s in SEEDS]
    write(full)
    assert len(R.load(f, SEEDS)["strategies"]) == 12
    for bad, why in (
        (full[:-1], "missing"),
        (full + [{**row, "seed": 2000}], "unregistered"),
        (full + [full[0]], "two results"),
        (full + [{**row, "seed": 1, "error": "boom"}], "boom"),
        ([{**r, "tag": "odd"} for r in full], "unknown tag"),
    ):
        write(bad)
        with pytest.raises(ValueError, match=why):
            R.load(f, SEEDS)


def test_emergency_share_of_the_ceiling():
    rows = [_ev("b0", "ev_none", s, 600) for s in SEEDS]
    rows += [_ev("b0", "ev_wave", s, 400 + s % 5) for s in SEEDS]
    rows += [_ev("b0", "ev_ceiling", s, 200) for s in SEEDS]
    rows += [_ev("b0", "ev_wave_yield", s, 300) for s in SEEDS]
    rows += [_ev("b0", "ev_ceiling_yield", s, 100) for s in SEEDS]
    e, y = R.emergency(rows)
    assert y["variant"] == "wave_yield"
    assert y["share_of_ceiling_pct"] == pytest.approx(60, abs=1)  # of its own, higher bound
    assert e["variant"] == "wave" and e["change"]["verdict"] == "better"
    assert e["change"]["pct"] == pytest.approx(-33, abs=1)
    assert e["share_of_ceiling_pct"] == pytest.approx(50, abs=1)
    assert e["target_met"] is False  # 33 % is below the 50 % of the proposal


@pytest.mark.parametrize(
    ("pct", "verdict", "want"),
    [(-40, "better", "met"), (-10, "better", "partial"), (-40, "no clear difference", "not_met"),
     (5, "worse", "not_met")],
)  # fmt: skip
def test_met_needs_the_target_and_a_clear_difference(pct, verdict, want):
    assert R.status({"pct": pct, "verdict": verdict}, -30.6) == want


def test_rows_of_other_owners_stay_pending():
    c = {"pct": -20.0, "pct_ci95": 2.0, "p_holm": 0.001, "n": 12, "verdict": "better"}
    tab = {"pm": {"s1": {k: {"vs": {"b0": c}} for k, *_ in R.TARGETS}}}
    card = R.scorecard(tab, "s1", "pm", 0, 99)
    assert [r["status"] for r in card] == [
        "partial", "partial", "met", "partial", "met", "pending", "pending"
    ]  # fmt: skip
    assert all(r.get("owner") for r in card if r["status"] == "pending")


def _run(strategy, seed, delay, tag="", scenario="pm"):
    return {"scenario": scenario, "strategy": strategy, "seed": seed, "tag": tag, "scale": 1.0,
            "total_delay_veh_h": delay + seed % 4}  # fmt: skip


def _groups():
    plain = [_run(st, s, d + (s * i) % 3, scenario=sc) for s in SEEDS for sc in ("pm", "off")
             for i, (st, d) in enumerate((("b0", 100), ("b1", 80), ("s1", 70)))]  # fmt: skip
    return {"strategies": plain,
            "measures": [_run("b0", s, 90 + s % 3, "m_bays") for s in SEEDS],
            "robustness": [_run("s1", s, 75 + s % 3, "rob_link_loss") for s in SEEDS]
            + [_run(st, s, d + (s * i) % 3, "rob_demand120") for s in SEEDS
               for i, (st, d) in enumerate((("b0", 200), ("b1", 150), ("s1", 190)))]}  # fmt: skip


def test_a_street_measure_is_compared_with_todays_streets():
    metric = S.metrics(2150)["delay"]
    rows = R.measure_rows(_groups())
    assert {r["scenario"] for r in rows} == {"pm"}  # the measure was built for this one only
    out = S.compare(rows, metric)
    assert out["b0"]["pm"]["b0|bays"]["verdict"] == "better"
    assert out["b1"]["pm"]["b0|bays"]["verdict"] == "worse"


def test_robustness_uses_the_right_baseline_per_case():
    by = {e["case"]: e for e in R.robustness(_groups(), "s1", S.metrics(2150)["delay"], "pm")}
    assert by["link_loss"]["vs_b0"]["verdict"] == "better"  # against the undisturbed B0
    assert by["link_loss"]["vs_normal"]["verdict"] == "worse"
    assert by["demand120"]["vs_b0"]["diff"] == pytest.approx(-10, abs=2)  # 190 - 200, not - 100
    assert by["demand120"]["vs_b1"]["verdict"] == "worse"  # a loss is reported as a loss


def _full_row(strategy, seed, delay, scenario="pm_peak_100", tag=""):
    """A complete run row: every metric of the report can be read from it."""
    d = delay + 3 * (seed % 4)
    approach = {"edge1": {"delay_s": d / 10, "vehicles": 100 + seed % 3, "los": "C", "street": "X"}}
    return {
        **_run(strategy, seed, delay, tag, scenario), "throughput_veh_h": 9000 - d,
        "left_in_network": 900, "never_entered": 10, "network_speed_kmh": 20, "vehicle_km": 2e4,
        "mfd": [[t * 60, 1500 + d, 100, 5] for t in range(30, 120)],
        "routes": {"konak_to_alsancak": {"mean_s": 300 + d, "p90_s": 400 + d, "free_s": 200.0}},
        "bus": {"min_per_km": 3 + d / 1000},
        "pilots": {"basmane": {"delay_s": d / 10, "max_queue_veh": 20, "approaches": approach}},
        "spillback_h": d / 50, "side_street_delay_p95_s": 400 - d, "max_red_s": 120,
        "co2_g_per_km": 300 + d, "fuel_l_per_100km": 14, "mean_stops": 4, "teleports": 0,
        "deadlock_intervals": 0, "safety_violations": 0,
    }  # fmt: skip


def test_the_report_names_the_gain_the_price_and_the_simulation(tmp_path):
    from corridor_ai.reporting.results_v2_0_report import report, write

    level = (("b0", 200), ("b1", 160), ("s1_acyclic", 120))
    rows = [_full_row(st, s, d + (s * i) % 3, sc) for s in SEEDS
            for sc in ("pm_peak_100", "am_peak_100")
            for i, (st, d) in enumerate(level)]  # fmt: skip
    f = tmp_path / "runs.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows))
    res = R.build(f, SEEDS, "s1_acyclic", 2150)
    d = res["detail"]["pm_peak_100"]["b0"]
    assert d["pilots"]["basmane"]["los"] == "C" and len(d["mfd"]) == 90
    (tmp_path / "NOTES.md").write_text("## Limitations\n\nhand-written")
    write(res, tmp_path)
    text = (tmp_path / "REPORT.md").read_text("utf-8")
    assert "**Simulation only.**" in text and "hand-written" in text
    assert "Side streets: 95th percentile delay, pm_peak_100, against B0" in text  # the price
    assert "pending: Tolga (hardware)" in text and "pending: Ayça" in text
    assert (tmp_path / "figures" / "delay_vs_b0.png").exists()
    assert (tmp_path / "tables" / "strategies.csv").read_text().count("\n") > 100
    assert "+street" not in report(res, {}, [])  # no measure was run, none is claimed


def test_scorecard_compares_the_ambulance_with_today_and_never_calls_the_mac_met():
    def runs(strategy, tag, seconds):
        return [{"scenario": "pm", "strategy": strategy, "tag": tag, "seed": s,
                 "ev": {"trips": {"1": {"time_s": seconds + s, "arrived": True}}}}
                for s in range(12)]  # fmt: skip

    ev = R.emergency(runs("b0", "ev_none", 500) + runs("s1", "ev_none", 400)
                     + runs("s1", "ev_wave", 200) + runs("s1", "ev_ceiling", 190))  # fmt: skip
    (row,) = R.green_wave_row(ev, "s1", "pm")
    assert round(row["measured_pct"]) == -59 and round(ev[0]["change"]["pct"]) == -49
    assert R.green_wave_row([], "s1", "pm") == []
    (edge,) = R.edge_latency_row()
    assert edge["status"] == "partial" and "not the edge device" in edge["conditions"]


def test_ablations_compare_with_the_same_strategy_without_the_change():
    def rows(strategy, delay):
        row = {"scenario": "pm", "strategy": strategy}
        return [{**row, "seed": s, "d": delay + s % 3} for s in SEEDS]

    metric = S.Metric("delay", "veh-h", "less", lambda r: r["d"])
    runs = rows("b0", 400) + rows("s3", 200) + rows("s3_no_spillback", 300) + rows("s1", 100)
    runs += rows("s1+gate", 90) + rows("s1@six", 500)
    got = {e["strategy"]: e for e in R.ablations(runs, metric, "pm")}
    assert {k: e["full"] for k, e in got.items()} == {"s3_no_spillback": "s3", "s1+gate": "s1"}
    assert round(got["s3_no_spillback"]["vs_full"]["pct"]) == 50
    assert round(got["s1+gate"]["vs_full"]["pct"]) == -10


def test_the_primary_result_is_repeated_without_the_seeds_used_before():
    """The three seeds carry an effect that must vanish when they are left out."""
    delay = S.metrics(2150)["delay"]
    rows = [{"scenario": "pm", "strategy": st, "seed": s,
             "total_delay_veh_h": 1000 + s % 7 - (500 if st == "s1" and s in R.USED_BEFORE else 0)}
            for st in ("b0", "b1", "s1") for s in SEEDS]  # fmt: skip
    got = R.untouched_seeds(rows, "s1", delay, "pm")
    assert [(c["strategy"], c["against"]) for c in got["changes"]] == [
        ("s1", "b0"), ("s1", "b1"), ("b1", "b0")]  # fmt: skip
    assert all(c["n"] == 9 and c["diff"] == 0 for c in got["changes"])


def test_turkish_tables_use_turkish_number_formats():
    from corridor_ai.reporting.recommendation import turkish

    assert turkish("−18.4 % (−20.4 … +8.8)") == "−%18,4 (−20,4 … +8,8)"
    assert turkish("180,000 … 250,000") == "180.000 … 250.000"
    assert turkish("S2: DQN (v1.0), p95") == "S2: DQN (v1.0), p95"


# --- results v3.0
V3_SEEDS = list(range(1100, 1112))


def test_every_family_is_corrected_on_its_own_and_numbers_reach_the_report(tmp_path):
    rows = [
        _full_row(st, s, base + s % 4, sc)
        for sc in ("am_peak_100", "offpeak")
        for st, base in (("b0", 1000), ("b1", 1000 if sc == "offpeak" else 900))
        for s in V3_SEEDS
    ]
    f = tmp_path / "runs.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows))
    block = {"seeds": V3_SEEDS, "primary": ["am_peak_100"], "package": "b1",
             "scenarios": ["am_peak_100", "offpeak"]}  # fmt: skip
    res = V3.build(f, {**portfolio(), "final_v3": block})
    delay = res["vs_b0"]["delay"]
    assert delay["am_peak_100"]["b1"]["verdict"] == "better"
    assert delay["offpeak"]["b1"]["verdict"] == "no clear difference"
    V3.write(res, tmp_path)
    text = (tmp_path / "REPORT.md").read_text("utf-8")
    assert "**−10.0 %" in text and "Simulation only" in text
    assert "NaN" not in (tmp_path / "results.json").read_text("utf-8")


def test_a_shorter_route_is_not_credited_to_the_green_wave():
    times = {"ev_none": 600, "ev_wave": 400, "ev_ceiling": 200,
             "ev_none_fast": 400, "ev_wave_fast": 300, "ev_ceiling_fast": 200}  # fmt: skip
    rows = [_ev("b0", t, s, v) for t, v in times.items() for s in V3_SEEDS]
    e = {x["variant"]: x for x in R.emergency(rows)}
    assert set(e) == {"wave", "wave_fast"}
    assert e["wave_fast"]["change"]["pct"] == pytest.approx(-25, abs=0.5)  # same route
    assert e["wave_fast"]["vs_today"]["pct"] == pytest.approx(-50, abs=0.5)  # route included
    assert e["wave_fast"]["share_of_ceiling_pct"] == pytest.approx(50, abs=1)
