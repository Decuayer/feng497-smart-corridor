"""End-to-end demo: signal control, emergency corridor, 15-min forecast, LLM briefing.

    python -m corridor_ai.demo                      # about 1-2 min on 8+ cores
    python -m corridor_ai.demo --provider template  # no local model needed

One seed on the PLACEHOLDER ``toy_corridor``; a short, presentation-friendly
``demo.md`` (also printed). The full multi-seed results are in ai/README.md.

1. **Signal control** (30 min after warm-up): fixed-time, Webster and the
   trained DQN (``--dqn``; skipped if the checkpoint is missing).
   Webster runs at the assumed s = 1800 veh/h/lane and, if the saturation-flow
   sweep exists, also at its best s for this demand.
2. **Emergency green corridor** (1 h, 10 EVs, peak demand): EV transit without
   vs with preemption, for fixed-time and DQN as base controller.
3. **15-min density forecast**: the last full backtest
   (``ai/runs/forecasting/toy_28d``), or a quick 10-day backtest if it is missing,
   and the bottleneck-alert comparison (Gaussian vs incident-aware) if available.
4. **Operator briefing** from a synthetic log with injected lane closures and the
   online incident-aware forecast alerts, via the configured LLM provider
   (template fallback), with the grounding check.

Outputs: ai/runs/demo/<timestamp>/demo.md and demo.json.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from multiprocessing import get_context
from pathlib import Path
from typing import Any

from corridor_ai.common.paths import AI_DIR, RUNS_DIR

FIXTURE = "toy_corridor"
DEFAULT_DQN = AI_DIR / "checkpoints/dqn/toy_corridor/301b_dqn_seed0/model_final.pt"
FULL_BACKTEST = RUNS_DIR / "forecasting/toy_28d/backtest/metrics.json"
ALERTS = RUNS_DIR / "forecasting/toy_28d/alerts/alerts.json"
WEBSTER_SWEEP = RUNS_DIR / "eval/webster_sensitivity/best.json"
BANNER = (
    "Placeholder fixture `toy_corridor`: relative results on a placeholder network, "
    "**not the real digital twin**. One seed; multi-seed results are in `ai/README.md`."
)
LABEL = {"fixed_time": "Fixed-time (today)", "webster": "Webster", "dqn": "DQN (MARL)"}


@dataclasses.dataclass(frozen=True)
class DemoConfig:
    seed: int = 1000
    signal_scale: float = 1.0
    signal_horizon_s: int = 1800
    ev_scale: float = 1.5
    ev_horizon_s: int = 3600
    ev_count: int = 10
    log_scenario: int = 1  # synthetic scenario with two lane closures and forecast alerts
    dqn: str | None = str(DEFAULT_DQN)
    provider: str | None = None  # None = ai/configs/llm.yaml (+ .env)
    forecast: str = "auto"  # auto | quick | skip


# ----------------------------------------------------------------- workers
def _signal(dc: DemoConfig, controller: str, out: Path) -> dict[str, Any]:
    from corridor_ai.common.config import load_experiment_config
    from corridor_ai.common.registry import load_fixture
    from corridor_ai.control.webster import WebsterParams
    from corridor_ai.marl.evaluate import run_plan_controller, run_policy

    cfg = load_experiment_config("ai/configs/marl_dqn.yaml", overrides={
        "fixture": FIXTURE, "sim.horizon_s": dc.signal_horizon_s})  # fmt: skip
    fx = load_fixture(FIXTURE)
    d = out / "sumo" / f"signal_{controller}"
    if controller == "dqn":
        m = run_policy(fx, cfg, Path(dc.dqn), dc.seed, dc.signal_scale, d)
    elif controller.startswith("webster_s"):  # Webster at another saturation flow
        params = dataclasses.replace(WebsterParams.from_config(),
                                     saturation_flow_vphpl=float(controller[9:]))  # fmt: skip
        m = run_plan_controller(fx, cfg, "webster", dc.seed, dc.signal_scale, d,
                                webster_params=params)  # fmt: skip
    else:
        m = run_plan_controller(fx, cfg, controller, dc.seed, dc.signal_scale, d)
    keys = ("mean_travel_time_s", "mean_waiting_time_s", "co2_g_per_km", "arrived",
            "safety_violations", "drift_mismatches")  # fmt: skip
    return {k: float(m.get(k, float("nan"))) for k in keys}


def _ev(dc: DemoConfig, base: str, preempt: bool, out: Path) -> dict[str, Any]:
    from corridor_ai.common.config import load_experiment_config
    from corridor_ai.common.registry import load_fixture
    from corridor_ai.emergency import evaluate as ev

    cfg = load_experiment_config("ai/configs/emergency.yaml", overrides={
        "fixture": FIXTURE, "sim.horizon_s": dc.ev_horizon_s,
        "emergency.ev_count": dc.ev_count})  # fmt: skip
    fx = load_fixture(FIXTURE)
    d = out / "sumo" / f"ev_{base}_{'pre' if preempt else 'base'}"
    if base == "dqn":
        r = ev.run_policy(fx, cfg, Path(dc.dqn), dc.seed, dc.ev_scale, preempt, d, label="dqn")
    else:
        r = ev.run_fixed_time(fx, cfg, dc.seed, dc.ev_scale, preempt, d)
    dur = [e["duration_s"] for e in r["ev"] if e["arrived"]]
    return {"ev_median_s": statistics.median(dur) if dur else float("nan"),
            "ev_arrived": len(dur), "ev_total": len(r["ev"]),
            "preemptions": len(r["activations"]),
            "safety_violations": float(r["safety_violations"]),
            "drift_mismatches": float(r["drift_mismatches"])}  # fmt: skip


def _logs(dc: DemoConfig, out: Path) -> dict[str, Any]:
    from corridor_ai.decision_support.config import load_llm_config
    from corridor_ai.decision_support.synthetic_logs import run_scenario

    return run_scenario(load_llm_config(env=False).synthetic, dc.log_scenario, out / "logs")


def _task(args):
    kind, dc, a, b, out = args
    if kind == "signal":
        return _signal(dc, a, out)
    if kind == "ev":
        return _ev(dc, a, b, out)
    return _logs(dc, out)


def best_saturation_flow(scale: float) -> float | None:
    """Best Webster saturation flow from the sensitivity sweep (toy_corridor, this demand)."""
    if not WEBSTER_SWEEP.exists():
        return None
    best = json.loads(WEBSTER_SWEEP.read_text("utf-8")).get(f"{FIXTURE}@{scale:g}")
    return float(best["best_s"]) if best else None


def label(c: str) -> str:
    if c == "webster":
        return "Webster (s = 1800, assumed)"
    if c.startswith("webster_s"):
        return f"Webster (s = {c[9:]}, best in sweep)"
    return LABEL[c]


# ---------------------------------------------------------------- sections
def forecast_section(dc: DemoConfig, out: Path) -> dict[str, Any] | None:
    if dc.forecast == "skip":
        return None
    if dc.forecast == "auto" and FULL_BACKTEST.exists():
        m = json.loads(FULL_BACKTEST.read_text("utf-8"))
        src = "last full backtest: 28 simulated days, 14 test days, IZUM-calibrated"
    else:
        from corridor_ai.common.registry import load_fixture
        from corridor_ai.forecasting.backtest import BacktestConfig, evaluate, load_dataset
        from corridor_ai.forecasting.scenario import ScenarioConfig, generate

        data = out / "forecast_data"
        generate(ScenarioConfig(days=10), data, jobs=max(1, (os.cpu_count() or 2) - 2))
        bcfg = BacktestConfig(train_days=7)
        m = evaluate(load_dataset(data, bcfg, list(load_fixture(FIXTURE).agents)), bcfg)
        m.pop("_res", None)
        src = "quick backtest: 10 simulated days, 3 test days, uncalibrated profile"
    keep = ("naive", "snaive_week", "ets", "gbm")
    alerts = None
    if ALERTS.exists():
        a = json.loads(ALERTS.read_text("utf-8"))
        pick = {"gbm (Gaussian)": "Forecast ± error (gbm)",
                "classifier + incident flags": "Incident-aware classifier"}  # fmt: skip
        alerts = {"events": a["events"], "rows": {
            pick[k]: next(s for s in v["scores"] if s["level"] == 0.5)
            for k, v in a["methods"].items() if k in pick}}  # fmt: skip
    return {"source": src, "best": m["best_model"], "success": bool(m["success"]),
            "alerts": alerts,
            "pooled": {k: m["pooled"][k] for k in keep if k in m["pooled"]},
            "peak": {k: m["pooled_peak"][k] for k in keep
                     if k in m.get("pooled_peak", {})}}  # fmt: skip


def briefing_section(dc: DemoConfig, out: Path) -> dict[str, Any]:
    from corridor_ai.decision_support.briefing import generate_briefing
    from corridor_ai.decision_support.config import load_llm_config
    from corridor_ai.decision_support.evaluate import score
    from corridor_ai.decision_support.facts import build_facts, display_names
    from corridor_ai.decision_support.llm_client import LLMError, make_client
    from corridor_ai.decision_support.synthetic_logs import load_scenario

    cfg = load_llm_config()
    if dc.provider:
        cfg = dataclasses.replace(cfg, provider=dc.provider)
    events, man = load_scenario(out / "logs" / f"scenario_{dc.log_scenario:02d}")
    sheet = build_facts(events, (man["start"], man["end"]))
    try:
        client = make_client(cfg)
    except LLMError:
        client = None
    res = generate_briefing(sheet, cfg, client)
    s = score(sheet, res.briefing, man)
    return {"provider": res.provider if not res.fallback else f"template (fallback from "
            f"{cfg.provider})", "model": res.model, "briefing": res.briefing,
            "ungrounded": res.final_report.ungrounded, "attempts": res.attempts,
            "latency_s": round(res.latency_s, 1), "n_events": man["n_events"],
            "window": sheet.window, "date": sheet.date,
            "incidents": f"{s['incidents_reported']}/{s['incidents']}",
            "forecast_alerts": None if man.get("forecast_alerts") is None else {
                "n": len(man["forecast_alerts"]),
                "verified": sum(bool(x["exceeded"]) for x in man["forecast_alerts"]),
                "checkable": sum(x["exceeded"] is not None for x in man["forecast_alerts"]),
                "reported": s.get("forecast_alerts_reported", 0)},
            "injected": [f"{i['kind'].replace('_', ' ')} at "
                         f"{display_names().get(i['intersection_id'], i['intersection_id'])} "
                         f"{i['start_hhmm']}-{i['end_hhmm']}"
                         for i in man["incidents"]]}  # fmt: skip


# ------------------------------------------------------------------ render
def _forecast_line(fa: dict | None) -> list[str]:
    if fa is None:
        return ["Forecast alerts: not available (fit the model with "
                "`python -m corridor_ai.forecasting.alerts --data ai/runs/forecasting/toy_28d`).",
                ""]  # fmt: skip
    return [f"Incident-aware forecast alerts in this log: {fa['n']} ({fa['verified']} of "
            f"{fa['checkable']} checkable were followed by > 40 veh/km/lane 15 min later); "
            f"{fa['reported']} appear in the briefing.", ""]  # fmt: skip


def _pct(new: float, base: float) -> str:
    return f"{100 * (new / base - 1):+.0f} %".replace("-", "−") if base else "–"


def render(res: dict[str, Any], dc: DemoConfig) -> str:
    from corridor_ai.decision_support.facts import display_names

    names = display_names()
    L = ["# Izmir Smart Corridor: AI demo (v0.1.0)", "", f"> {BANNER}", ""]
    sig = res.get("signal") or {}
    if sig:
        ft = sig.get("fixed_time", {})
        L += [f"## 1. Adaptive signal control ({dc.signal_horizon_s // 60} min, demand "
              f"{dc.signal_scale:g}×, seed {dc.seed})", "",
              "| Controller | Travel time | Waiting time | Safety violations |",
              "|---|---|---|---|"]  # fmt: skip
        for c, m in sig.items():
            rel = (
                ""
                if c == "fixed_time"
                else (f" ({_pct(m['mean_waiting_time_s'], ft.get('mean_waiting_time_s', 0))})")
            )
            L.append(f"| {label(c)} | {m['mean_travel_time_s']:.0f} s | "
                     f"{m['mean_waiting_time_s']:.1f} s{rel} | "
                     f"{m['safety_violations'] + m['drift_mismatches']:.0f} |")  # fmt: skip
        L += ["", "Fixed-time is the untuned placeholder plan, so Webster is the fair benchmark. "
              "Its saturation flow is an ASSUMPTION until measured; the best value comes from "
              "the 1500-1900 veh/h/lane sweep (lowest 10-seed mean; one seed can differ).",
              ""]  # fmt: skip
    evr = res.get("ev") or {}
    if evr:
        L += [f"## 2. Emergency green corridor ({dc.ev_horizon_s // 60} min, {dc.ev_count} "
              f"EVs, demand {dc.ev_scale:g}×)", "",
              "| Base controller | EV transit, median: no preemption → preemption | Faster by |"
              " Safety violations |", "|---|---|---|---|"]  # fmt: skip
        for base, pair in evr.items():
            b, p = pair["base"], pair["pre"]
            gain = 100 * (1 - p["ev_median_s"] / b["ev_median_s"])
            viol = sum(x["safety_violations"] + x["drift_mismatches"] for x in (b, p))
            L.append(f"| {LABEL[base]} | {b['ev_median_s']:.0f} s → {p['ev_median_s']:.0f} s | "
                     f"**{gain:.0f} %** | {viol:.0f} |")  # fmt: skip
        L += ["", "Target: ≥ 50 % vs today's fixed-time control. Against a learned "
              "controller the gain is capped (EVs still drive behind cars).", ""]  # fmt: skip
    fc = res.get("forecast")
    if fc:
        L += [f"## 3. 15-min density forecast ({fc['source']})", "",
              "| Model | MAE | RMSE | MAPE | MAE in peaks |", "|---|---|---|---|---|"]  # fmt: skip
        nm = {"naive": "Naive (last value)", "snaive_week": "Same time last week",
              "ets": "Holt-Winters (ETS)", "gbm": "Gradient boosting"}  # fmt: skip
        for k, m in fc["pooled"].items():
            pk = fc["peak"].get(k, {}).get("MAE", float("nan"))
            star = "**" if k == fc["best"] else ""
            L.append(f"| {star}{nm[k]}{star} | {m['MAE']:.2f} | {m['RMSE']:.2f} | "
                     f"{m['MAPE_%']:.0f} % | {pk:.2f} |")  # fmt: skip
        if "naive" in fc["pooled"] and fc["best"] in fc["pooled"]:
            red = 1 - fc["pooled"][fc["best"]]["MAE"] / fc["pooled"]["naive"]["MAE"]
            L += ["", f"Density in veh/km/lane. Best model: {nm.get(fc['best'], fc['best'])}, "
                  f"{100 * red:.0f} % lower MAE than naive.", ""]  # fmt: skip
        al = fc.get("alerts")
        if al:
            L += [f"**Bottleneck alerts** (density > 40 veh/km/lane within 15 min, "
                  f"{al['events']} events, P ≥ 0.5):", "",
                  "| Alert method | Precision | Recall | F1 |", "|---|---|---|---|"]  # fmt: skip
            for k, sc in al["rows"].items():
                L.append(f"| {k} | {sc['precision']:.2f} | {sc['recall']:.2f} | "
                         f"{sc['F1']:.2f} |")  # fmt: skip
            L.append("")
    br = res.get("briefing")
    if br:
        who = br["provider"] + (f" `{br['model']}`" if br["model"] else "")
        L += [f"## 4. Operator briefing from system logs (synthetic, {br['window'][0]}-"
              f"{br['window'][1]}, {br['n_events']} events)", "",
              f"Injected: {'; '.join(br['injected'])}. Generated by {who} in "
              f"{br['latency_s']} s; grounding check: **{br['ungrounded']} ungrounded items**, "
              f"incidents reported {br['incidents']}.", "",
              *_forecast_line(br.get("forecast_alerts")),
              f"> {br['briefing']['summary']}", ">"]  # fmt: skip
        for a in br["briefing"]["alerts"][:6]:
            where = names.get(a.get("intersection_id") or "", "Corridor")
            L.append(f"> - **{a['severity'].upper()}** {a['time_range']} {where}: {a['text']}")
        more = len(br["briefing"]["alerts"]) - 6
        if more > 0:
            L.append(f"> - … {more} more alerts")
        L.append("")
    L.append(f"_Generated {res['generated']} in {res['runtime_s']:.0f} s._")
    return "\n".join(L) + "\n"


# -------------------------------------------------------------------- main
def run(dc: DemoConfig, out: Path, jobs: int) -> dict[str, Any]:
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    use_dqn = bool(dc.dqn) and Path(dc.dqn).exists()
    if dc.dqn and not use_dqn:
        print(f"[demo] DQN checkpoint not found ({dc.dqn}); DQN rows are skipped")
    s_best = best_saturation_flow(dc.signal_scale)
    sig = ["fixed_time", "webster"] + ([f"webster_s{s_best:g}"] if s_best and s_best != 1800
                                       else []) + (["dqn"] if use_dqn else [])  # fmt: skip
    bases = ["fixed_time"] + (["dqn"] if use_dqn else [])
    tasks = [("logs", dc, None, None, out)]
    tasks += [("ev", dc, b, p, out) for b in bases for p in (False, True)]
    tasks += [("signal", dc, c, None, out) for c in sig]
    with ProcessPoolExecutor(min(jobs, len(tasks)), mp_context=get_context("spawn")) as pool:
        results = list(pool.map(_task, tasks))
    by = dict(zip([(t[0], t[2], t[3]) for t in tasks], results, strict=True))
    res: dict[str, Any] = {
        "signal": {c: by[("signal", c, None)] for c in sig},
        "ev": {b: {"base": by[("ev", b, False)], "pre": by[("ev", b, True)]} for b in bases},
    }
    res["forecast"] = forecast_section(dc, out)
    res["briefing"] = briefing_section(dc, out)
    res["generated"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    res["runtime_s"] = time.time() - t0
    res["config"] = dataclasses.asdict(dc)
    text = render(res, dc)
    (out / "demo.md").write_text(text, "utf-8")
    (out / "demo.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str),
                                   "utf-8")  # fmt: skip
    return res


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--provider", choices=("template", "ollama", "openai_compatible"))
    ap.add_argument("--dqn", default=str(DEFAULT_DQN), help="DQN checkpoint; 'none' to skip")
    ap.add_argument("--forecast", choices=("auto", "quick", "skip"), default="auto")
    ap.add_argument("--seed", type=int, default=1000)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    dc = DemoConfig(seed=args.seed, provider=args.provider, forecast=args.forecast,
                    dqn=None if args.dqn == "none" else args.dqn)  # fmt: skip
    out = args.out or RUNS_DIR / "demo" / datetime.now().strftime("%Y%m%d-%H%M%S")
    res = run(dc, out, args.jobs)
    print(render(res, dc))
    print(f"-> {out / 'demo.md'}")


if __name__ == "__main__":
    main()
