"""Deterministic fact sheet from ``system_log_event`` logs.

The LLM never sees raw logs, only this fact sheet. Each fact has an id (F1, F2,
…) and carries the event ids it was built from, the exact intersection ids,
local clock times (HH:MM) and numbers. The grounding validator checks every
entity, time and number in a briefing against the facts it cites.

Fact kinds:

* ``log_window``  – what the log covers (F1, always present);
* ``accident`` / ``lane_closure`` – an edge-camera detection paired with its
  ``lane_cleared`` event (same correlation id); ``ongoing`` if not cleared;
* ``congestion`` – a queue-threshold episode on one approach (onset event + the
  ``queue_normal`` event); episodes on one approach closer than
  ``merge_gap_min`` are merged;
* ``emergency`` – one emergency-vehicle request with its preemptions and recoveries;
* ``sensor_fault`` – ``sensor_offline`` paired with ``sensor_online``;
* ``forecast`` – a ``forecast_alert`` from the incident-aware 15-min forecast
  (probability that density exceeds the threshold, density now);
* ``fallback`` – lights that went back to their local Webster plan; reports less than
  ``FALLBACK_GAP_MIN`` apart are one event of the network, not one per light;
* ``other`` – any remaining warning-or-worse event, with its message verbatim.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from corridor_ai.common.registry import load_intersections

INCIDENT_KINDS = ("accident", "lane_closure")
FALLBACK_GAP_MIN = 2.0


def display_names() -> dict[str, str]:
    return {i.id: i.display_name for i in load_intersections()}


@dataclass
class Fact:
    fact_id: str
    kind: str
    intersection_ids: tuple[str, ...]
    date: str
    start: str  # HH:MM local
    end: str | None
    text: str
    numbers: dict[str, float] = field(default_factory=dict)
    event_ids: tuple[str, ...] = ()
    severity: str = "info"
    ongoing: bool = False
    approach: str | None = None
    correlation_id: str | None = None

    @property
    def times(self) -> tuple[str, ...]:
        return tuple(t for t in (self.start, self.end) if t)

    def line(self) -> str:
        where = ",".join(self.intersection_ids) or "-"
        span = f"{self.start}-{self.end}" if self.end else (
            f"{self.start}-(ongoing)" if self.ongoing else self.start)  # fmt: skip
        nums = " ".join(f"{k}={_fmt(v)}" for k, v in self.numbers.items())
        return f"{self.fact_id} | {self.kind} | {where} | {span} | {nums} | {self.text}"


@dataclass
class FactSheet:
    facts: list[Fact]
    date: str
    window: tuple[str, str]

    def by_id(self) -> dict[str, Fact]:
        return {f.fact_id: f for f in self.facts}

    def render(self) -> str:
        names = display_names()
        legend = "; ".join(f"{k} = {v}" for k, v in names.items())
        head = (f"Date {self.date}, log window {self.window[0]}-{self.window[1]} (local time).\n"
                f"Intersection ids: {legend}.\n"
                "Columns: fact_id | kind | intersection_ids | time | numbers | text")  # fmt: skip
        return head + "\n" + "\n".join(f.line() for f in self.facts)


def _fmt(v: float) -> str:
    return f"{v:.0f}" if float(v).is_integer() else f"{v:.1f}"


def _local(ts: str) -> datetime:
    return datetime.fromisoformat(ts).replace(tzinfo=None)


def _hhmm(ts: str) -> str:
    return _local(ts).strftime("%H:%M")


def _minutes(a: str, b: str) -> int:
    """Whole minutes between the displayed HH:MM times (so text and numbers agree)."""
    fa, fb = (_local(x).replace(second=0, microsecond=0) for x in (a, b))
    return int((fb - fa).total_seconds() // 60)


def _name(iid: str | None) -> str:
    return display_names().get(iid or "", iid or "unknown location")


def build_facts(events: list[dict[str, Any]], window: tuple[str, str] | None = None,
                merge_gap_min: float = 10.0) -> FactSheet:  # fmt: skip
    """Fact sheet for the log; ``window`` = (start, end) ISO times of the queried period
    (default: first and last event)."""
    ev = sorted(events, key=lambda e: (e["timestamp"], e["event_type"]))
    if not ev:
        raise ValueError("empty log")
    t_first, t_last = window or (ev[0]["timestamp"], ev[-1]["timestamp"])
    date = _local(t_first).date().isoformat()
    used: set[str] = set()
    pending: list[tuple[str, Fact]] = []  # (sort key, fact without id)

    def add(sort_ts: str, fact: Fact) -> None:
        pending.append((sort_ts, fact))

    by_cid: dict[str, list[dict]] = defaultdict(list)
    for e in ev:
        if e.get("correlation_id"):
            by_cid[e["correlation_id"]].append(e)

    # incidents --------------------------------------------------------------
    for e in ev:
        if e["event_type"] not in ("accident_detected", "lane_blocked"):
            continue
        kind = "accident" if e["event_type"] == "accident_detected" else "lane_closure"
        group = by_cid.get(e.get("correlation_id") or "", [e])
        clear = next((x for x in group if x["event_type"] == "lane_cleared"
                      and x["timestamp"] >= e["timestamp"]), None)  # fmt: skip
        appr = (e.get("data") or {}).get("approach")
        iid = e.get("intersection_id")
        what = "Accident (stopped vehicle)" if kind == "accident" else "Lane closure"
        where = f"on the {appr} approach of {_name(iid)}" if appr else f"at {_name(iid)}"
        nums: dict[str, float] = {}
        if clear:
            dur = _minutes(e["timestamp"], clear["timestamp"])
            nums["duration_min"] = dur
            text = (f"{what} {where} detected at {_hhmm(e['timestamp'])}, lane "
                    f"{e.get('lane_id', '?')}; cleared at {_hhmm(clear['timestamp'])} "
                    f"after {dur} min.")  # fmt: skip
        else:
            text = (f"{what} {where} detected at {_hhmm(e['timestamp'])}, lane "
                    f"{e.get('lane_id', '?')}; not cleared by the end of the log.")  # fmt: skip
        ids = [e["event_id"]] + ([clear["event_id"]] if clear else [])
        used.update(ids)
        add(e["timestamp"], Fact("", kind, (iid,) if iid else (), date, _hhmm(e["timestamp"]),
                                 _hhmm(clear["timestamp"]) if clear else None, text, nums,
                                 tuple(ids), "critical" if kind == "accident" else "warning",
                                 clear is None, appr, e.get("correlation_id")))  # fmt: skip

    # congestion episodes -----------------------------------------------------
    episodes: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in ev:
        if e["event_type"] != "queue_threshold_exceeded":
            continue
        d = e.get("data") or {}
        group = by_cid.get(e.get("correlation_id") or "", [e])
        end = next((x for x in group if (x.get("data") or {}).get("subtype") == "queue_normal"),
                   None)  # fmt: skip
        peak = (end or {}).get("data", {}).get("peak_queue_vehicles", d.get("queue_vehicles", 0))
        key = (e.get("intersection_id") or "", d.get("approach") or "")
        ids = [e["event_id"]] + ([end["event_id"]] if end else [])
        used.update(ids)
        epi = {"start": e["timestamp"], "end": end["timestamp"] if end else None,
               "peak": max(peak, d.get("queue_vehicles", 0)), "ids": ids,
               "threshold": d.get("threshold_vehicles")}  # fmt: skip
        lst = episodes[key]
        if (
            lst
            and lst[-1]["end"]
            and (_local(epi["start"]) - _local(lst[-1]["end"]) <= timedelta(minutes=merge_gap_min))
        ):
            last = lst[-1]
            last.update(end=epi["end"], peak=max(last["peak"], epi["peak"]),
                        ids=last["ids"] + ids, merged=last.get("merged", 1) + 1)  # fmt: skip
        else:
            lst.append(epi)
    for (iid, appr), lst in episodes.items():
        for p in lst:
            nums = {"peak_queue_vehicles": p["peak"]}
            if p["end"]:
                nums["duration_min"] = _minutes(p["start"], p["end"])
                tail = f"until {_hhmm(p['end'])} ({nums['duration_min']:.0f} min)"
            else:
                tail = "still above threshold at the end of the log"
            text = (f"Queue above threshold on the {appr} approach of {_name(iid)} from "
                    f"{_hhmm(p['start'])} {tail}; peak {p['peak']} halting vehicles.")  # fmt: skip
            add(p["start"], Fact("", "congestion", (iid,), date, _hhmm(p["start"]),
                                 _hhmm(p["end"]) if p["end"] else None, text, nums,
                                 tuple(p["ids"]), "warning", p["end"] is None, appr))  # fmt: skip

    # emergency vehicles -----------------------------------------------------
    for e in ev:
        if e["event_type"] != "emergency_request_received":
            continue
        cid = e.get("correlation_id") or ""
        group = by_cid.get(cid, [e])
        starts = [x for x in group if x["event_type"] == "preemption_started"]
        ends = [x for x in group if x["event_type"] == "preemption_ended"]
        recs = [x for x in group if x["event_type"] == "recovery_completed"]
        inter: list[str] = []
        for x in starts:
            if x.get("intersection_id") and x["intersection_id"] not in inter:
                inter.append(x["intersection_id"])
        vehicle = e["message"].split(" from ")[-1].split(";")[0] if " from " in e["message"] \
            else "emergency vehicle"  # fmt: skip
        last = max([x["timestamp"] for x in ends] or [e["timestamp"]])
        nums: dict[str, float] = {"preempted_intersections": len(inter)}
        rec_s = [float((x.get("data") or {}).get("recovery_s", 0)) for x in recs]
        if rec_s:
            nums["max_recovery_s"] = round(max(rec_s))
        names = ", ".join(_name(i) for i in inter) or "none"
        text = (f"Emergency vehicle {vehicle}: priority request at {_hhmm(e['timestamp'])}; "
                f"signal preemption at {len(inter)} intersections ({names}); last release at "
                f"{_hhmm(last)}.")  # fmt: skip
        if rec_s:
            text += f" Queues recovered within {nums['max_recovery_s']:.0f} s after release."
        ids = [x["event_id"] for x in group]
        used.update(ids)
        add(e["timestamp"], Fact("", "emergency", tuple(inter) or ((e.get("intersection_id"),)
                                 if e.get("intersection_id") else ()), date,
                                 _hhmm(e["timestamp"]), _hhmm(last), text, nums, tuple(ids),
                                 "info", False, None, cid))  # fmt: skip

    # sensor faults ----------------------------------------------------------
    for e in ev:
        if e["event_type"] != "sensor_offline":
            continue
        group = by_cid.get(e.get("correlation_id") or "", [e])
        on = next((x for x in group if x["event_type"] == "sensor_online"), None)
        det = (e.get("data") or {}).get("detector_id", "")
        iid = e.get("intersection_id")
        if on:
            dur = _minutes(e["timestamp"], on["timestamp"])
            text = (
                f"Sensor {det} at {_name(iid)} offline from {_hhmm(e['timestamp'])} to "
                f"{_hhmm(on['timestamp'])} ({dur} min); queue data from it is missing."
            )
            nums = {"duration_min": dur}
        else:
            text = f"Sensor {det} at {_name(iid)} offline since {_hhmm(e['timestamp'])}."
            nums = {}
        ids = [e["event_id"]] + ([on["event_id"]] if on else [])
        used.update(ids)
        add(e["timestamp"], Fact("", "sensor_fault", (iid,) if iid else (), date,
                                 _hhmm(e["timestamp"]), _hhmm(on["timestamp"]) if on else None,
                                 text, nums, tuple(ids), "info", on is None))  # fmt: skip

    # forecast alerts (incident-aware 15-min forecast) ---------------------------
    for e in ev:
        if e["event_type"] != "forecast_alert":
            continue
        d = e.get("data") or {}
        iid = e.get("intersection_id")
        appr = d.get("approach")
        nums = {k: d[k] for k in ("probability_pct", "threshold", "horizon_min", "density_now")
                if k in d}  # fmt: skip
        target = (
            _local(e["timestamp"]).replace(second=0, microsecond=0)
            + timedelta(minutes=float(d.get("horizon_min", 0)))
        ).strftime("%H:%M")
        text = (
            f"Forecast alert at {_hhmm(e['timestamp'])}: density on the {appr} approach of "
            f"{_name(iid)} expected above {_fmt(d.get('threshold', 0))} veh/km/lane by "
            f"{target} (within {_fmt(d.get('horizon_min', 0))} min; probability "
            f"{_fmt(d.get('probability_pct', 0))} %, now {_fmt(d.get('density_now', 0))})."
        )
        used.add(e["event_id"])
        add(e["timestamp"], Fact("", "forecast", (iid,) if iid else (), date,
                                 _hhmm(e["timestamp"]), target, text, nums, (e["event_id"],),
                                 "warning", False, appr, e.get("correlation_id")))  # fmt: skip

    # fallback to the local plans, one fact per outage ----------------------------
    outages: list[list[dict[str, Any]]] = []
    for e in ev:
        if e["event_type"] != "fallback_webster_engaged" or e["severity"] in ("debug", "info"):
            continue
        last = _local(outages[-1][-1]["timestamp"]) if outages else None
        if last and _local(e["timestamp"]) - last <= timedelta(minutes=FALLBACK_GAP_MIN):
            outages[-1].append(e)
        else:
            outages.append([e])
    for group in outages:
        inter = list(dict.fromkeys(e["intersection_id"] for e in group if e.get("intersection_id")))
        ids = [e["event_id"] for e in group]
        used.update(ids)
        start, end = group[0]["timestamp"], group[-1]["timestamp"]
        where = f" ({', '.join(_name(i) for i in inter)})" if inter else ""
        text = (f"Fallback at {_hhmm(start)}: lights{where} ran their local Webster plan instead "
                "of the active strategy.")  # fmt: skip
        add(start, Fact("", "fallback", tuple(inter), date, _hhmm(start),
                        _hhmm(end) if _hhmm(end) != _hhmm(start) else None, text,
                        {"reports": len(group)}, tuple(ids), "warning"))  # fmt: skip

    # anything else at warning level or above ----------------------------------
    for e in ev:
        if e["event_id"] in used or e["severity"] in ("debug", "info"):
            continue
        iid = e.get("intersection_id")
        where = f" at {_name(iid)}" if iid else ""
        add(e["timestamp"], Fact("", "other", (iid,) if iid else (), date,
                                 _hhmm(e["timestamp"]), None,
                                 f"{e['event_type'].replace('_', ' ').capitalize()}{where}: "
                                 f"{e['message']}", {},
                                 (e["event_id"],), e["severity"]))  # fmt: skip

    pending.sort(key=lambda p: p[0])
    counts = defaultdict(int)
    for _, f in pending:
        counts[f.kind] += 1
    window = (_hhmm(t_first), _hhmm(t_last))
    summary_nums = {"events": len(ev), "accidents": counts["accident"],
                    "lane_closures": counts["lane_closure"],
                    "congestion_episodes": counts["congestion"],
                    "emergency_vehicles": counts["emergency"],
                    "sensor_faults": counts["sensor_fault"],
                    "forecast_alerts": counts["forecast"]}  # fmt: skip
    head = Fact("F1", "log_window", (), date, window[0], window[1],
                f"The log covers {window[0]}-{window[1]} on {date} with {len(ev)} events. "
                f"Counts: accidents {counts['accident']}, lane closures {counts['lane_closure']}, "
                f"congestion episodes {counts['congestion']}, emergency vehicles "
                f"{counts['emergency']}, sensor faults {counts['sensor_fault']}, forecast alerts "
                f"{counts['forecast']}.",
                summary_nums)  # fmt: skip
    facts = [head]
    for k, (_, f) in enumerate(pending, start=2):
        f.fact_id = f"F{k}"
        facts.append(f)
    return FactSheet(facts, date, window)
