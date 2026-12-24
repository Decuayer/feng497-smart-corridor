"""Operator briefing: template (deterministic) and LLM pipeline with grounding.

Pipeline for an LLM provider:

1. the fact sheet goes into the prompt (``prompts.py``), temperature 0, JSON mode;
2. the answer is parsed and checked by ``grounding.validate``;
3. if it fails, **one retry** with the validator errors fed back;
4. if it still fails (or the provider is unreachable), the **template** briefing
   is returned instead, and the result records why.

The template briefing is built only from fact fields, so it always passes the
validator (a unit test checks this on every synthetic scenario).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from corridor_ai.decision_support.config import LLMConfig
from corridor_ai.decision_support.facts import INCIDENT_KINDS, Fact, FactSheet, display_names
from corridor_ai.decision_support.grounding import GroundingReport, parse_briefing, validate
from corridor_ai.decision_support.llm_client import LLMClient, LLMError
from corridor_ai.decision_support.prompts import messages, retry_message

SEV_RANK = {"critical": 0, "warning": 1, "info": 2}
KIND_RANK = {"accident": 0, "lane_closure": 1, "other": 2, "fallback": 2, "emergency": 3,
             "sensor_fault": 4, "forecast": 5, "congestion": 6}  # fmt: skip


def _m(hhmm: str) -> int:
    t = datetime.strptime(hhmm, "%H:%M")
    return t.hour * 60 + t.minute


def _span(f: Fact) -> str:
    if f.end:
        return f"{f.start}-{f.end}"
    return f"{f.start}-ongoing" if f.ongoing else f.start  # a single moment


def _overlaps(a: Fact, b: Fact, end_default: str, before: int = 5, after: int = 15) -> bool:
    a0, a1 = _m(a.start) - before, _m(a.end or end_default) + after
    b0, b1 = _m(b.start), _m(b.end or end_default)
    return a0 <= b1 and b0 <= a1


def template_briefing(sheet: FactSheet, max_alerts: int = 12) -> dict[str, Any]:
    names = display_names()
    f1 = sheet.facts[0]
    n = {k: int(v) for k, v in f1.numbers.items()}
    summary = (f"Log {sheet.window[0]}-{sheet.window[1]} on {sheet.date}: accidents "
               f"{n['accidents']}, lane closures {n['lane_closures']}, emergency vehicles "
               f"{n['emergency_vehicles']}, congestion episodes {n['congestion_episodes']}, "
               f"sensor faults {n['sensor_faults']}, forecast alerts "
               f"{n.get('forecast_alerts', 0)} [F1].")  # fmt: skip
    incidents = [f for f in sheet.facts if f.kind in INCIDENT_KINDS]
    if incidents:
        f = incidents[0]
        what = "an accident" if f.kind == "accident" else "a lane closure"
        summary += (f" The first incident is {what} at {names[f.intersection_ids[0]]} from "
                    f"{f.start} [{f.fact_id}].")  # fmt: skip
    alerts: list[dict[str, Any]] = []
    linked: set[str] = set()
    cong = [f for f in sheet.facts if f.kind == "congestion"]
    for f in incidents:
        iid = f.intersection_ids[0]
        what = "Accident (stopped vehicle)" if f.kind == "accident" else "Lane closure"
        tail = f"to {f.end}" if f.end else "and not cleared by the end of the log"
        text = f"{what} on the {f.approach} approach of {names[iid]} from {f.start} {tail}"
        if "duration_min" in f.numbers:
            text += f" ({f.numbers['duration_min']:.0f} min)"
        text += f" [{f.fact_id}]."
        ids = [f.fact_id]
        rel = [c for c in cong if iid in c.intersection_ids and _m(c.start) >= _m(f.start) - 5
               and _overlaps(f, c, sheet.window[1])]  # fmt: skip
        if rel:
            c = max(rel, key=lambda c: c.numbers.get("peak_queue_vehicles", 0))
            text += (
                f" Queue above threshold on the {c.approach} approach from {c.start}, peak "
                f"{c.numbers['peak_queue_vehicles']:.0f} halting vehicles [{c.fact_id}]."
            )
            ids.append(c.fact_id)
            linked.update(x.fact_id for x in rel)
        alerts.append({"_kind": f.kind, "intersection_id": iid,
                       "severity": "critical" if f.kind == "accident" else "warning",
                       "time_range": _span(f), "fact_ids": ids, "text": text})  # fmt: skip
    for f in sheet.facts:
        if f.kind == "emergency":
            iid = f.intersection_ids[0] if f.intersection_ids else None
            text = f"{f.text} [{f.fact_id}]"
            alerts.append({"_kind": f.kind, "intersection_id": iid, "severity": "info",
                           "time_range": _span(f),
                           "fact_ids": [f.fact_id], "text": text})  # fmt: skip
        elif f.kind in ("sensor_fault", "fallback", "other", "forecast"):
            iid = f.intersection_ids[0] if f.intersection_ids else None
            sev = "info" if f.kind == "sensor_fault" else "warning"
            alerts.append({"_kind": f.kind, "intersection_id": iid, "severity": sev,
                           "time_range": _span(f),
                           "fact_ids": [f.fact_id], "text": f"{f.text} [{f.fact_id}]"})  # fmt: skip
    rest = sorted((c for c in cong if c.fact_id not in linked),
                  key=lambda c: (-c.numbers.get("duration_min", 1e9 if c.ongoing else 0),
                                 -c.numbers.get("peak_queue_vehicles", 0)))  # fmt: skip
    for c in rest:
        alerts.append({"_kind": "congestion", "intersection_id": c.intersection_ids[0],
                       "severity": "warning",
                       "time_range": _span(c), "fact_ids": [c.fact_id],
                       "text": f"{c.text} [{c.fact_id}]"})  # fmt: skip
    # incidents first, then emergency vehicles / sensor faults, forecasts, congestion
    # (stable: time order within a kind), so the cap drops congestion episodes first
    alerts.sort(key=lambda a: (SEV_RANK[a["severity"]] if a["_kind"] in INCIDENT_KINDS else 3,
                               KIND_RANK.get(a["_kind"], 9)))  # fmt: skip
    for a in alerts:
        a.pop("_kind")
    return {"summary": summary, "alerts": alerts[:max_alerts]}


@dataclass
class BriefingResult:
    briefing: dict[str, Any]
    provider: str  # who produced the final briefing: template | ollama | openai_compatible
    model: str
    fallback: bool
    attempts: int
    reports: list[GroundingReport] = field(default_factory=list)  # one per LLM attempt
    final_report: GroundingReport | None = None
    provider_errors: list[str] = field(default_factory=list)
    raw_outputs: list[str] = field(default_factory=list)
    latency_s: float = 0.0

    @property
    def first_attempt_ok(self) -> bool:
        return bool(self.reports) and self.reports[0].ok


def generate_briefing(sheet: FactSheet, cfg: LLMConfig, client: LLMClient | None) -> BriefingResult:
    t0 = time.perf_counter()
    if client is None:
        b = template_briefing(sheet, cfg.max_alerts)
        return BriefingResult(b, "template", "", False, 0, [], validate(b, sheet),
                              latency_s=time.perf_counter() - t0)  # fmt: skip
    res = BriefingResult({}, client.name, client.model, False, 0)
    msgs = messages(sheet, cfg.max_alerts)
    for attempt in range(cfg.max_retries + 1):
        res.attempts = attempt + 1
        try:
            raw = client.complete(msgs)
        except LLMError as exc:
            res.provider_errors.append(str(exc))
            break
        res.raw_outputs.append(raw)
        rep = validate(raw, sheet)
        res.reports.append(rep)
        if rep.ok:
            res.briefing, res.final_report = parse_briefing(raw), rep
            res.latency_s = time.perf_counter() - t0
            return res
        msgs = msgs + [{"role": "assistant", "content": raw},
                       retry_message(rep.format_errors + rep.errors)]  # fmt: skip
    b = template_briefing(sheet, cfg.max_alerts)
    res.briefing, res.provider, res.fallback = b, "template", True
    res.final_report = validate(b, sheet)
    res.latency_s = time.perf_counter() - t0
    return res


def render_markdown(sheet: FactSheet, b: dict[str, Any]) -> str:
    names = display_names()
    lines = [
        f"**Briefing {sheet.date}, {sheet.window[0]}-{sheet.window[1]}**",
        "",
        b["summary"],
        "",
    ]
    for a in b.get("alerts", []):
        where = names.get(a.get("intersection_id") or "", "corridor")
        lines.append(f"- **{a['severity'].upper()}** {a['time_range']} {where}: {a['text']}")
    return "\n".join(lines)
