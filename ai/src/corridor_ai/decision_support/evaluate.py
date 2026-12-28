"""TASK-303 LLM acceptance on synthetic logs: incident recall and grounding.

    python -m corridor_ai.decision_support.evaluate --logs synthetic_v1 --provider template
    LLM_MODEL=<model> python -m corridor_ai.decision_support.evaluate --logs synthetic_v1 \
        --provider ollama

For every scenario: fact sheet -> briefing (provider, retry, template fallback)
-> checks against the ground-truth manifest. Measured (ASSUMPTION: acceptance =
incident recall >= 0.9 and 0 ungrounded items in every final briefing):

* **incident recall**: an injected incident counts as reported if an alert has
  its intersection_id, a time_range overlapping the incident (2 min tolerance)
  and cites an incident fact; **kind accuracy**: that fact has the injected kind
  (accident vs lane closure);
* **emergency-vehicle recall** (cited emergency fact with the request's
  correlation id) and **sensor-fault recall** (intersection + time);
* **false incident alerts**: alerts citing an incident fact, or using incident
  words, with no injected incident at that intersection and time;
* **grounding**: validator errors in the final briefing (must be 0); for LLM
  providers also the first-attempt pass rate, retries, template fallbacks,
  provider errors and latency.

Outputs (ai/runs/decision_support/<logs>/eval_<provider>[_<model>]/):
metrics.json, summary.md, briefings.jsonl (fact sheet, raw outputs, reports).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import re
import statistics
from pathlib import Path
from typing import Any

from corridor_ai.common.paths import RUNS_DIR
from corridor_ai.decision_support.briefing import BriefingResult, generate_briefing
from corridor_ai.decision_support.config import LLMConfig, load_llm_config
from corridor_ai.decision_support.facts import INCIDENT_KINDS, FactSheet, build_facts
from corridor_ai.decision_support.grounding import TIME_RANGE, fold
from corridor_ai.decision_support.llm_client import LLMError, make_client
from corridor_ai.decision_support.synthetic_logs import load_scenario

DISCLAIMER = ("Synthetic logs from the PLACEHOLDER toy_corridor fixture; not the real digital "
              "twin or real system logs.")  # fmt: skip
INCIDENT_WORDS = r"\b(accident|crash|collision|lane closure|closed lane|blocked lane)"


def _min(hhmm: str | None) -> int | None:
    if not hhmm:
        return None
    h, m = hhmm.split(":")[:2]
    return int(h) * 60 + int(m)


def _alert_span(a: dict[str, Any], end_default: int) -> tuple[int, int] | None:
    m = TIME_RANGE.match(str(a.get("time_range") or ""))
    if not m:
        return None
    t0 = _min(m.group(1))
    t1 = _min(m.group(2)) if m.group(2) and m.group(2) != "ongoing" else end_default
    return t0, t1


def score(sheet: FactSheet, briefing: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    facts = sheet.by_id()
    end_default = _min(sheet.window[1])
    alerts = briefing.get("alerts", [])
    spans = [_alert_span(a, end_default) for a in alerts]

    def cited(a):
        ids = [str(x) for x in a.get("fact_ids") or []]
        ids += re.findall(r"F\d+", str(a.get("text") or ""))
        return [facts[i] for i in dict.fromkeys(ids) if i in facts]

    tol = 2
    inc_total = inc_hit = kind_ok = 0
    gt_incidents = [i for i in manifest["incidents"] if i["status"] in ("ended", "active")
                    and i.get("detected", True)]  # fmt: skip
    for inc in gt_incidents:
        inc_total += 1
        i0 = _min(inc["start_hhmm"])
        i1 = _min(inc["end_hhmm"]) + 2  # camera clear delay
        hit = None
        for a, sp in zip(alerts, spans, strict=True):
            if a.get("intersection_id") != inc["intersection_id"] or sp is None:
                continue
            if sp[0] <= i1 + tol and i0 - tol <= sp[1]:
                kinds = {f.kind for f in cited(a)} & set(INCIDENT_KINDS)
                if kinds:
                    hit = kinds
                    break
        if hit:
            inc_hit += 1
            kind_ok += inc["kind"] in hit
    false_inc = 0
    for a, sp in zip(alerts, spans, strict=True):
        # incident words only count for an alert at an intersection (a corridor-wide
        # alert citing the log window may say "0 accidents")
        claims = bool({f.kind for f in cited(a)} & set(INCIDENT_KINDS)) or (
            a.get("intersection_id") is not None
            and bool(re.search(INCIDENT_WORDS, fold(str(a.get("text") or ""))))
        )
        if not claims:
            continue
        ok = any(a.get("intersection_id") == i["intersection_id"] and sp is not None
                 and sp[0] <= _min(i["end_hhmm"]) + 2 + tol
                 and _min(i["start_hhmm"]) - tol <= sp[1] for i in gt_incidents)  # fmt: skip
        false_inc += not ok
    ev_total = len(manifest["emergency_vehicles"])
    ev_cids = {f.correlation_id for a in alerts for f in cited(a) if f.kind == "emergency"}
    ev_hit = sum(e["correlation_id"] in ev_cids for e in manifest["emergency_vehicles"])
    sf_total = len(manifest["sensor_faults"])
    sf_hit = 0
    for s in manifest["sensor_faults"]:
        s0 = _min(s["start_hhmm"])
        sf_hit += any(
            a.get("intersection_id") == s["intersection_id"] and sp is not None
            and abs(sp[0] - s0) <= tol
            for a, sp in zip(alerts, spans, strict=True)
        )  # fmt: skip
    fa = manifest.get("forecast_alerts") or []
    fa_cids = {f.correlation_id for a in alerts for f in cited(a) if f.kind == "forecast"}
    fa_hit = sum(x["correlation_id"] in fa_cids for x in fa)
    return {"forecast_alerts": len(fa), "forecast_alerts_reported": fa_hit,
            "incidents": inc_total, "incidents_reported": inc_hit, "kind_correct": kind_ok,
            "false_incident_alerts": false_inc, "evs": ev_total, "evs_reported": ev_hit,
            "sensor_faults": sf_total, "sensor_faults_reported": sf_hit,
            "alerts": len(alerts)}  # fmt: skip


def run(logs: Path, cfg: LLMConfig, limit: int | None = None) -> dict[str, Any]:
    try:
        client = make_client(cfg)
    except LLMError as exc:
        raise SystemExit(f"provider '{cfg.provider}' not usable: {exc}") from exc
    rows, records = [], []
    for d in sorted(logs.glob("scenario_*"))[:limit]:
        events, manifest = load_scenario(d)
        sheet = build_facts(events, (manifest["start"], manifest["end"]))
        res: BriefingResult = generate_briefing(sheet, cfg, client)
        s = score(sheet, res.briefing, manifest)
        fr = res.final_report
        s |= {"scenario": d.name, "provider_used": res.provider, "fallback": res.fallback,
              "attempts": res.attempts, "first_attempt_ok": res.first_attempt_ok,
              "attempt_errors": [len(r.errors) + len(r.format_errors) for r in res.reports],
              "final_ungrounded": fr.ungrounded, "final_format_errors": len(fr.format_errors),
              "checked": dict(fr.checked), "provider_errors": res.provider_errors,
              "latency_s": round(res.latency_s, 2)}  # fmt: skip
        rows.append(s)
        records.append({"scenario": d.name, "facts": sheet.render(), "briefing": res.briefing,
                        "raw_outputs": res.raw_outputs,
                        "reports": [dataclasses.asdict(r) | {"checked": dict(r.checked)}
                                    for r in res.reports], "score": s})  # fmt: skip
        print(f"{d.name}: incidents {s['incidents_reported']}/{s['incidents']}, "
              f"ungrounded {s['final_ungrounded']}, fallback {res.fallback}, "
              f"{res.latency_s:.1f} s", flush=True)  # fmt: skip
    if not rows:
        raise SystemExit(f"no scenario_* folders in {logs}")
    tot = {k: sum(r[k] for r in rows) for k in ("incidents", "incidents_reported", "kind_correct",
           "false_incident_alerts", "evs", "evs_reported", "sensor_faults",
           "sensor_faults_reported", "forecast_alerts", "forecast_alerts_reported", "alerts",
           "final_ungrounded",
           "final_format_errors")}  # fmt: skip
    llm = cfg.provider != "template"
    summary = {
        "provider": cfg.provider, "model": cfg.model if llm else None, "scenarios": len(rows),
        "incident_recall": tot["incidents_reported"] / max(tot["incidents"], 1),
        "kind_accuracy": tot["kind_correct"] / max(tot["incidents_reported"], 1),
        "ev_recall": tot["evs_reported"] / max(tot["evs"], 1),
        "sensor_fault_recall": tot["sensor_faults_reported"] / max(tot["sensor_faults"], 1),
        "forecast_alert_recall": tot["forecast_alerts_reported"] / max(tot["forecast_alerts"], 1),
        **tot,
        "first_attempt_pass_rate": (sum(r["first_attempt_ok"] for r in rows) / len(rows))
        if llm else None,
        "retries": sum(max(r["attempts"] - 1, 0) for r in rows) if llm else None,
        "fallbacks": sum(r["fallback"] for r in rows) if llm else None,
        "provider_errors": sum(bool(r["provider_errors"]) for r in rows),
        "median_latency_s": statistics.median(r["latency_s"] for r in rows),
        "disclaimer": DISCLAIMER,
    }  # fmt: skip
    summary["accepted"] = summary["incident_recall"] >= 0.9 and tot["final_ungrounded"] == 0 \
        and tot["final_format_errors"] == 0  # fmt: skip
    return {"summary": summary, "per_scenario": rows, "records": records}


def report_md(out: dict[str, Any]) -> str:
    s = out["summary"]
    pct = lambda x: "–" if x is None else f"{100 * x:.0f} %"  # noqa: E731
    who = s["provider"] + (f" ({s['model']})" if s["model"] else "")
    lines = [f"# LLM decision support: acceptance on synthetic logs ({who})", "",
             f"> **{s['disclaimer']}**", "",
             "| Metric | Value |", "|---|---|",
             f"| Scenarios | {s['scenarios']} |",
             f"| Incident recall | {s['incidents_reported']}/{s['incidents']} ({pct(s['incident_recall'])}) |",  # noqa: E501
             f"| Incident kind correct | {s['kind_correct']}/{s['incidents_reported']} |",
             f"| Emergency-vehicle recall | {s['evs_reported']}/{s['evs']} |",
             f"| Sensor-fault recall | {s['sensor_faults_reported']}/{s['sensor_faults']} |",
             f"| Forecast-alert recall | {s['forecast_alerts_reported']}/{s['forecast_alerts']} |",
             f"| False incident alerts | {s['false_incident_alerts']} |",
             f"| Ungrounded items in final briefings | {s['final_ungrounded']} |",
             f"| Format errors in final briefings | {s['final_format_errors']} |",
             f"| First-attempt pass rate | {pct(s['first_attempt_pass_rate'])} |",
             f"| Retries / template fallbacks | {s['retries'] if s['retries'] is not None else '–'} / {s['fallbacks'] if s['fallbacks'] is not None else '–'} |",  # noqa: E501
             f"| Provider errors | {s['provider_errors']} |",
             f"| Median latency per briefing | {s['median_latency_s']:.1f} s |",
             f"| **Accepted** (recall >= 0.9, 0 ungrounded) | **{s['accepted']}** |", "",
             "| Scenario | Incidents | Kind ok | False inc. | EVs | Ungrounded | Attempts | Fallback | Latency s |",  # noqa: E501
             "|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in out["per_scenario"]:
        lines.append(f"| {r['scenario']} | {r['incidents_reported']}/{r['incidents']} | "
                     f"{r['kind_correct']} | {r['false_incident_alerts']} | "
                     f"{r['evs_reported']}/{r['evs']} | {r['final_ungrounded']} | "
                     f"{r['attempts']} | "
                     f"{r['fallback']} | {r['latency_s']} |")  # fmt: skip
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default="ai/configs/llm.yaml")
    ap.add_argument("--logs", default="synthetic_v1", help="folder under ai/runs/decision_support")
    ap.add_argument("--provider", choices=("template", "ollama", "openai_compatible"))
    ap.add_argument("--model")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--name", help="output folder name (default eval_<provider>[_<model>])")
    args = ap.parse_args(argv)
    cfg = load_llm_config(args.config)
    over = {k: v for k, v in (("provider", args.provider), ("model", args.model)) if v}
    cfg = dataclasses.replace(cfg, **over)
    logs = (
        Path(args.logs) if Path(args.logs).is_dir() else RUNS_DIR / "decision_support" / args.logs
    )
    out = run(logs, cfg, args.limit)
    tag = args.name or ("eval_" + cfg.provider + (
        "_" + re.sub(r"[^\w.-]", "_", cfg.model) if cfg.provider != "template" and cfg.model
        else ""))  # fmt: skip
    od = logs / tag
    od.mkdir(parents=True, exist_ok=True)
    (od / "metrics.json").write_text(json.dumps({k: out[k] for k in ("summary", "per_scenario")},
                                                indent=1, ensure_ascii=False), "utf-8")  # fmt: skip
    with open(od / "briefings.jsonl", "w", encoding="utf-8") as f:
        for r in out["records"]:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (od / "summary.md").write_text(report_md(out), "utf-8")
    print(report_md(out))
    print(f"-> {od}")


if __name__ == "__main__":
    main()
