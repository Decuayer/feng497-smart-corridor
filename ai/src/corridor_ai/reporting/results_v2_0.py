"""Numbers of results v2.0 (izmir_twin_v2) from the finished runs of the registered evaluation.

Reads runs.jsonl of `corridor_ai.congestion.evaluate`, starts no simulation. A failed run, a
missing seed or a run on a seed outside the registered set stops the build: nothing is dropped
silently (docs/congestion/evaluation_plan.md).

Run groups, by tag: none = strategies; `m_*` = street measures; `rob_*` = robustness cases;
`ev_*` = emergency variants.

    python -m corridor_ai.reporting.results_v2_0 --runs DIR/runs.jsonl --out results.json
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from itertools import product
from pathlib import Path
from typing import Any

from corridor_ai.common.paths import AI_DIR
from corridor_ai.congestion import stats as S
from corridor_ai.congestion.evaluate import portfolio
from corridor_ai.congestion.kpi import los

Row = dict[str, Any]
GROUPS = {"m_": "measures", "rob_": "robustness", "ev_": "emergency"}
# Proposal targets as a relative change against today's plans (README "KPI targets").
TARGETS = (
    ("route_ratio", "Average travel time (peak)", "24.5 → 17 min (−30.6 %)", -30.6),
    ("pilot_delay", "Waiting time at the intersections", "85 → 55 s (−35.3 %)", -35.3),
    ("co2", "CO₂ emissions", "185 → 148 g/km (−20.0 %)", -20.0),
)
EV_TARGET_PCT = -50.0
# Ablations of S3 (policies in configs/strategies.yaml) -> what was taken away. Guard and gating are
# recognised by their suffix.
S3_WITHOUT = {
    "s3_no_hold": "no minimum hold",
    "s3_queue_reward": "queue reward instead of pressure",
    "s3_no_spillback": "no spillback penalty",
    "s3_no_curriculum": "no demand curriculum",
}
# Test seeds that an earlier camera scenario had already run on (disclosed in the registered plan).
USED_BEFORE = (1000, 1001, 1002)
ADDED = {"guard": "spillback guard added", "gate": "perimeter gating added"}


def group_of(row: Row) -> str:
    tag = row.get("tag") or ""
    if not tag:
        return "strategies"
    for prefix, name in GROUPS.items():
        if tag.startswith(prefix):
            return name
    raise ValueError(f"unknown tag {tag!r}")


def load(path: Path, seeds: tuple[int, ...]) -> dict[str, list[Row]]:
    """group -> rows; complete over the registered seeds or an error."""
    rows = [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]
    if failed := [r for r in rows if "error" in r]:
        raise ValueError(f"{len(failed)} failed runs, first: {failed[0]['error']}")
    seen: dict[tuple, set[int]] = defaultdict(set)
    out: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        key = (r["scenario"], r["strategy"], r.get("tag") or "", r["scale"])
        if r["seed"] in seen[key]:
            raise ValueError(f"two results for {key} seed {r['seed']}")
        seen[key].add(r["seed"])
        out[group_of(r)].append(r)
    if gaps := {k: sorted(v ^ set(seeds)) for k, v in seen.items() if v != set(seeds)}:
        raise ValueError(f"missing or unregistered seeds: {gaps}")
    return dict(out)


def label(strategy: str, tag: str) -> str:
    """`s1_acyclic|street_package`: a strategy together with a street measure."""
    return f"{strategy}|{tag.removeprefix('m_')}" if tag else strategy


def measure_rows(groups: dict[str, list[Row]]) -> list[Row]:
    """Runs with a street measure next to the runs without one, in the same scenarios. The
    baselines stay today's streets: a measure must not hide in its own baseline."""
    tagged = groups.get("measures", [])
    scenarios = {r["scenario"] for r in tagged}
    plain = [r for r in groups["strategies"] if r["scenario"] in scenarios]
    return plain + [{**r, "strategy": label(r["strategy"], r["tag"])} for r in tagged]


def robustness(
    groups: dict[str, list[Row]], package: str, metric: S.Metric, primary: str
) -> list[dict[str, Any]]:
    """Package against B0 and B1 in every case. Demand cases have their own baselines; sensor and
    link cases use the undisturbed ones, because fixed-time plans need neither."""
    plain = [r for r in groups["strategies"] if r["scenario"] == primary]
    cases: dict[str, list[Row]] = defaultdict(list)
    for r in groups.get("robustness", []):
        cases[r["tag"].removeprefix("rob_")].append(r)
    out = []
    for case, rows in cases.items():
        have = {r["strategy"] for r in rows}
        both = rows + [r for r in plain if r["strategy"] in {"b0", "b1"} - have]
        data = {k[1]: v for k, v in S.by_seed(both, metric.get).items()}
        normal = S.by_seed(plain, metric.get)[(primary, package)]
        out.append({"case": case, **{f"vs_{b}": S.paired(data[b], data[package])
                                     for b in ("b0", "b1")},
                    "vs_normal": S.paired(normal, data[package])})  # fmt: skip
    for ref in ("vs_b0", "vs_b1", "vs_normal"):
        adjusted = S.holm({i: e[ref]["p"] for i, e in enumerate(out)})
        for i, e in enumerate(out):
            e[ref]["p_holm"] = adjusted[i]
            e[ref]["verdict"] = S.verdict(e[ref], metric.better)
    return out


def ablations(rows: list[Row], metric: S.Metric, primary: str) -> list[dict[str, Any]]:
    """One change at a time: the changed strategy against the same strategy without the change."""
    data = {st: v for (sc, st), v in S.by_seed(rows, metric.get).items() if sc == primary}
    out = []
    for st in sorted(data):
        base, _, extra = st.rpartition("+")
        full, what = ("s3", S3_WITHOUT[st]) if st in S3_WITHOUT else (base, ADDED.get(extra))
        if what and full in data:
            out.append({"strategy": st, "full": full, "change": what,
                        "vs_full": S.paired(data[full], data[st])})  # fmt: skip
    adjusted = S.holm({i: e["vs_full"]["p"] for i, e in enumerate(out)})
    for i, e in enumerate(out):
        e["vs_full"]["p_holm"] = adjusted[i]
        e["vs_full"]["verdict"] = S.verdict(e["vs_full"], metric.better)
    return out


def untouched_seeds(
    rows: list[Row], package: str, metric: S.Metric, primary: str
) -> dict[str, Any]:
    """The primary result again without the seeds that were not completely untouched."""
    kept = [r for r in rows if r["scenario"] == primary and r["seed"] not in USED_BEFORE]
    data = {st: v for (_, st), v in S.by_seed(kept, metric.get).items()}
    return {"left_out": list(USED_BEFORE),
            "changes": [{"strategy": st, "against": b, **S.paired(data[b], data[st])}
                        for st, b in ((package, "b0"), (package, "b1"), ("b1", "b0"))
                        if st != b and {st, b} <= set(data)]}  # fmt: skip


def table(rows: list[Row], metrics: dict[str, S.Metric]) -> dict[str, Any]:
    """scenario -> strategy -> metric -> {mean, ci95, n, vs: {b0: …, b1: …}}"""
    out: dict[str, Any] = defaultdict(lambda: defaultdict(dict))
    for name, m in metrics.items():
        for (scen, strat), v in S.by_seed(rows, m.get).items():
            out[scen][strat][name] = {**S.mean_ci(v.values()), "vs": {}}
        for base, scens in S.compare(rows, m).items():
            for scen, strats in scens.items():
                for strat, c in strats.items():
                    out[scen][strat][name]["vs"][base] = c
    return {k: dict(v) for k, v in out.items()}


def emergency(rows: list[Row]) -> list[dict[str, Any]]:
    """Ambulance trips per variant. Share of the ceiling = time saved / time that the same trip
    would save on a nearly empty corridor with every light pre-cleared. The seed is the unit of the
    statistics: trips of one run share the same traffic."""
    runs = {(r["scenario"], r["strategy"], r["tag"], r["seed"]): r["ev"]["trips"] for r in rows}

    def seed_mean(key: tuple) -> float:
        return statistics.fmean(t["time_s"] for t in runs[key].values())

    # `*_fast`: the ambulance takes the fastest route. Its gain is measured on that same route, so
    # that a shorter way is never credited to the green wave (`vs_today` holds both together).
    references = {
        f"ev_{a}{b}" for a, b in product(("none", "ceiling", "ceiling_yield"), ("", "_fast"))
    }
    variants = sorted({k[:3] for k in runs if k[2] not in references})
    out = []
    for scen, strat, tag in variants:
        seeds = sorted(k[3] for k in runs if k[:3] == (scen, strat, tag))
        route = "_fast" if tag.endswith("_fast") else ""
        base = {s: seed_mean((scen, strat, f"ev_none{route}", s)) for s in seeds}
        new = {s: seed_mean((scen, strat, tag, s)) for s in seeds}
        # vehicles that drivers make way for also drive faster: they need their own bound
        yielding = "_yield" if tag.removesuffix("_fast").endswith("_yield") else ""
        bound = f"ev_ceiling{yielding}{route}"
        free = [seed_mean(k) for k in runs if k[0] == scen and k[2] == bound]
        c = S.paired(base, new)
        today = (scen, "b0", "ev_none")  # what the proposal compares with
        now = {s: seed_mean((*today, s)) for s in seeds if (*today, s) in runs}
        ceiling = 100 * (statistics.fmean(free) / statistics.fmean(base.values()) - 1)
        out.append({
            "scenario": scen, "strategy": strat, "variant": tag.removeprefix("ev_"),
            "base_s": statistics.fmean(base.values()), "time_s": statistics.fmean(new.values()),
            "vs_today": S.paired(now, new) if len(now) == len(seeds) else None,
            "change": c, "ceiling_pct": ceiling, "share_of_ceiling_pct": 100 * c["pct"] / ceiling,
            "not_arrived": sum(not t["arrived"] for s in seeds
                               for t in runs[(scen, strat, tag, s)].values()),
            "target_met": c["pct"] <= EV_TARGET_PCT and S.verdict(c, "less") == "better",
        })  # fmt: skip
    adjusted = S.holm({i: e["change"]["p"] for i, e in enumerate(out)})
    for i, e in enumerate(out):
        e["change"]["p_holm"] = adjusted[i]
        e["change"]["verdict"] = S.verdict(e["change"], "less")
        e["target_met"] = e["target_met"] and e["change"]["verdict"] == "better"
    both = {i: e["vs_today"] for i, e in enumerate(out) if e["vs_today"]}
    for i, p in S.holm({i: c["p"] for i, c in both.items()}).items():
        both[i]["p_holm"] = p
        both[i]["verdict"] = S.verdict(both[i], "less")
    return out


def green_wave_row(ev: list[dict[str, Any]], package: str, scenario: str) -> list[dict[str, Any]]:
    """Package with the green wave against today's plans without one; drivers do not make way."""
    e = next((e for e in ev if (e["scenario"], e["strategy"], e["variant"])
              == (scenario, package, "wave") and e["vs_today"]), None)  # fmt: skip
    if e is None:
        return []
    c = e["vs_today"]
    return [{"kpi": "Emergency vehicle travel time", "target": "12 → 4.5 min, at least −50 %",
             "target_pct": EV_TARGET_PCT, "measured_pct": c["pct"], "ci95_pct": c["pct_ci95"],
             "p_holm": c["p_holm"], "status": status(c, EV_TARGET_PCT),
             "conditions": f"{package} with green wave against b0 without, {scenario}, "
                           f"{c['n']} seeds, simulation"}]  # fmt: skip


def edge_latency_row() -> list[dict[str, Any]]:
    """The committed benchmark. Never "met": the target is for the edge device, not a Mac."""
    path = AI_DIR.parent / "dashboard" / "public" / "edge_benchmark.json"
    b = json.loads(path.read_text("utf-8"))
    p95 = [r["p95_ms"] for r in b["runtimes"] if "p95_ms" in r]
    ok = max(p95) < b["target_ms"]
    return [{"kpi": "Edge inference latency", "target": f"under {b['target_ms']:g} ms",
             "measured_text": f"p95 {min(p95):.1f} to {max(p95):.1f} ms, by runtime",
             "status": "partial" if ok else "not_met",
             "conditions": f"benchmark of {b['date']}, {b['device']}; Jetson pending"}]  # fmt: skip


def detail(rows: list[Row], scenarios: tuple[str, ...]) -> dict[str, Any]:
    """scenario -> strategy -> what a table of means cannot show: level of service per pilot and
    approach, vehicles in the network over time, named routes, spillback per light."""
    runs: dict[tuple, list[Row]] = defaultdict(list)
    for r in rows:
        if r["scenario"] in scenarios and "pilots" in r:
            runs[(r["scenario"], r["strategy"])].append(r)
    out: dict[str, Any] = defaultdict(dict)
    for (scen, strat), rs in sorted(runs.items()):
        pilots = {}
        for p in rs[0]["pilots"]:
            d = statistics.fmean(r["pilots"][p]["delay_s"] for r in rs)
            approaches = {}
            for e, a in rs[0]["pilots"][p]["approaches"].items():
                seen = [r["pilots"][p]["approaches"][e] for r in rs]
                if n := sum(x["vehicles"] for x in seen):  # weighted: a quiet run counts less
                    x = sum(v["delay_s"] * v["vehicles"] for v in seen if v["vehicles"]) / n
                    approaches[e] = {"street": a["street"], "vehicles": n / len(rs), "delay_s": x,
                                     "los": los(x)}  # fmt: skip
            pilots[p] = {"delay_s": d, "los": los(d), "approaches": approaches}
        lights: dict[str, float] = defaultdict(float)
        for r in rs:
            for k, v in r.get("spillback_s_by_light", {}).items():
                lights[k] += v / 60 / len(rs)
        routes = {}
        for name, v in rs[0]["routes"].items():
            got = [r["routes"][name] for r in rs if r["routes"][name]["mean_s"] is not None]
            if got:
                routes[name] = {
                    "mean_s": statistics.fmean(x["mean_s"] for x in got),
                    "p90_s": statistics.fmean(x["p90_s"] for x in got),
                    "free_s": v["free_s"], "runs": len(got),
                }  # fmt: skip
        out[scen][strat] = {
            "vehicle_km": (
                statistics.fmean(r["vehicle_km"] for r in rs if "vehicle_km" in r)
                if any("vehicle_km" in r for r in rs)
                else None
            ),  # runs before 2026-12-20 do not have it
            "pilots": pilots,
            "routes": routes,
            "spillback_min_by_light": {k: round(v, 2) for k, v in sorted(lights.items())},
            "mfd": [  # [second, vehicles in the network, finished per minute], mean of the runs
                [pts[0][0], *(round(statistics.fmean(p[i] for p in pts), 1) for i in (1, 2))]
                for pts in zip(*(r["mfd"] for r in rs), strict=True)
            ],
        }
    return dict(out)


def status(c: dict[str, Any], target_pct: float) -> str:
    """met: the target change is reached and significant; partial: right way and significant."""
    if c["verdict"] != "better":
        return "not_met"
    return "met" if c["pct"] <= target_pct else "partial"


def scorecard(
    tab: dict[str, Any],
    package: str,
    scenario: str,
    violations: float,
    runs: int,
    measures: dict[str, Any] | None = None,
    ev: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Package against today's plans (B0). Rows of other owners stay pending with their name.
    The status is that of the signals alone; `with_measures` shows the same with street works."""
    out = []
    for key, label, target, pct in TARGETS:
        c = tab[scenario][package][key]["vs"]["b0"]
        out.append({
            "kpi": label, "target": target, "target_pct": pct, "measured_pct": c["pct"],
            "ci95_pct": c["pct_ci95"], "p_holm": c["p_holm"], "status": status(c, pct),
            "conditions": f"{package} against b0, {scenario}, {c['n']} seeds, simulation",
            "with_measures": [
                {"package": st, "measured_pct": m["pct"], "ci95_pct": m["pct_ci95"],
                 "p_holm": m["p_holm"], "status": status(m, pct)}
                for st, v in (measures or {}).get(scenario, {}).items()
                if st.startswith(f"{package}|") for m in [v[key]["vs"]["b0"]]
            ],
        })  # fmt: skip
    out += green_wave_row(ev or [], package, scenario) + edge_latency_row()
    out.append({"kpi": "Signal safety violations", "target": "0", "measured": violations,
                "status": "met" if violations == 0 else "not_met",
                "conditions": f"all {runs} evaluation runs, simulation"})  # fmt: skip
    out += [
        {"kpi": "Fail-safe response", "target": "under 35 ms", "status": "pending",
         "owner": "Tolga (hardware)"},
        {"kpi": "Queueing, Webster from field values, CAPEX/OPEX", "target": "analysis report",
         "status": "pending", "owner": "Ayça"},
    ]  # fmt: skip
    return out


SCENARIO_NAMES = {
    "pm_peak_100": "Evening peak, 100 % demand (estimated)",
    "am_peak_100": "Morning peak, 100 % demand (counted)",
    "pm_peak_110": "Evening peak, 110 %",
    "pm_peak_120": "Evening peak, 120 %",
    "pm_incident": "Evening peak with an incident",
    "event_kordon": "Event on the Kordon",
    "offpeak": "Off-peak",
}
PRIMARY = "pm_peak_100"


def build(
    runs: Path, seeds: tuple[int, ...], package: str, critical: float, primary: str = PRIMARY
) -> dict[str, Any]:
    """Everything the report and the dashboard show, from the run rows alone."""
    groups = load(runs, seeds)
    metrics = S.metrics(critical)
    every = [r for rows in groups.values() for r in rows]
    violations = sum(r["safety_violations"] for r in every)
    tab = table(groups["strategies"], metrics)
    # only the strategies that also ran with a street measure, not every ablation again
    both = {r["strategy"] for r in groups.get("measures", [])}
    compared = [r for r in measure_rows(groups) if r["strategy"].partition("|")[0] in both]
    measures = table(compared, metrics) if "measures" in groups else {}
    ev = emergency(groups["emergency"]) if "emergency" in groups else []
    return {
        "meta": {
            "title": "Results v2.0 on the digital twin izmir_twin_v2",
            "source": "SUMO digital twin izmir_twin_v2 (simulation), corridor_ai.congestion",
            "seeds": list(seeds), "runs": len(every), "package": package, "primary": primary,
            "critical_vehicles": critical, "min_seeds": S.MIN_SEEDS,
        },
        "metrics": {k: {"label": m.label, "unit": m.unit, "better": m.better, "note": m.note}
                    for k, m in metrics.items()},
        "scenario_names": {k: SCENARIO_NAMES.get(k, k) for k in tab},
        "route_names": {k: v["label"] for k, v in portfolio()["routes"].items()},
        "scorecard": scorecard(tab, package, primary, violations, len(every), measures, ev),
        "strategies": tab,
        "measures": measures,
        "detail": detail(
            measure_rows(groups) if measures else groups["strategies"], (primary, "am_peak_100")
        ),
        "ablations": ablations(groups["strategies"], metrics["delay"], primary),
        "untouched_seeds": untouched_seeds(
            groups["strategies"], package, metrics["delay"], primary
        ),
        "robustness": robustness(groups, package, metrics["delay"], primary)
        if "robustness" in groups else [],
        "emergency": ev,
    }  # fmt: skip


def compact(x: Any) -> Any:
    """Six significant digits: more than any table shows, and a smaller file."""
    if isinstance(x, dict):
        return {k: compact(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [compact(v) for v in x]
    return float(f"{x:.6g}") if isinstance(x, float) else x


def main(argv: list[str] | None = None) -> int:
    from corridor_ai.congestion.evaluate import TEST_SEEDS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    cfg = portfolio()
    res = build(args.runs, TEST_SEEDS, cfg["final"]["package"], cfg["mfd"]["critical_vehicles"])
    from corridor_ai.reporting.recommendation import summary

    res["recommendation"] = summary(res)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(compact(res), indent=1, ensure_ascii=False, allow_nan=False), "utf-8"
    )
    from corridor_ai.reporting.results_v2_0_report import write

    write(res, args.out.parent)
    print(f"{args.out}: {res['meta']['runs']} runs; REPORT.md, figures and tables next to it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
