"""Operator briefing service: live logs -> fact sheet -> grounded briefing -> dashboard.

    python -m corridor_ai.bridge.briefing --env-file .env --interval 300
    python -m corridor_ai.bridge.briefing --env-file .env --provider template   # no model needed

It subscribes to the logs of all modules (``logs/+``) and uses the decision-support pipeline
unchanged: the LLM sees only the fact sheet, its text must pass the grounding check, and otherwise
the template is used. Nothing ungrounded is published. The service runs apart from the bridge, so
a slow model never delays signal control.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import threading
import time
from collections import OrderedDict
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from corridor_ai.bridge.link import Client, MqttSettings, environment
from corridor_ai.bridge.messages import build, parse
from corridor_ai.common.registry import intersection_ids
from corridor_ai.decision_support.briefing import generate_briefing, template_briefing
from corridor_ai.decision_support.config import PROVIDERS, LLMConfig, load_llm_config
from corridor_ai.decision_support.facts import Fact, FactSheet, build_facts
from corridor_ai.decision_support.grounding import validate
from corridor_ai.decision_support.llm_client import LLMClient, LLMError, make_client

log = logging.getLogger("briefing")
LOCAL = ZoneInfo("Europe/Istanbul")  # the fact sheet shows local clock times
MAX_EVENTS = 5000


def _utc(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def to_v01(msg: dict[str, Any], pilots: set[str]) -> dict[str, Any]:
    """v0.2 log message -> the event form of decision_support, in local time.

    The briefing covers the six pilots. Events of other lights keep their text, not their id.
    """
    p = msg["payload"]
    when = datetime.fromisoformat(msg["timestamp"]).astimezone(LOCAL)
    event = {
        "event_id": msg["message_id"],
        "timestamp": when.isoformat(timespec="milliseconds"),
        "source": p["component"],
        "severity": p["severity"],
        "event_type": p["event_type"],
        "message": p["message"],
        "correlation_id": msg["correlation_id"],
        "data": p.get("data") or {},
    }
    if p.get("intersection_id") in pilots:
        event["intersection_id"] = p["intersection_id"]
    if "lane_id" in p:
        event["lane_id"] = p["lane_id"]
    return event


def grounded_template(sheet: FactSheet, max_alerts: int) -> dict[str, Any]:
    """Template briefing without the alerts that fail the check.

    Live log messages are free text from any module and may name things that are no fact.
    """
    b = template_briefing(sheet, max_alerts)
    b["alerts"] = [
        a for a in b["alerts"] if validate({"summary": b["summary"], "alerts": [a]}, sheet).ok
    ]
    return b


def capped_severity(alert: dict[str, Any], facts: dict[str, Fact]) -> dict[str, Any]:
    """The grounding check does not cover severity, so a model may call a normal ambulance trip
    critical. An alert is never more severe than the facts it cites."""
    order = ["info", "warning", "critical"]
    cited = [facts[i].severity for i in alert["fact_ids"] if i in facts]
    limit = max((order.index(s) if s in order else 2 for s in cited), default=0)
    out = {k: v for k, v in alert.items() if v is not None}
    out["severity"] = order[min(order.index(alert["severity"]), limit)]
    return out


class BriefingService:
    """No MQTT code here: ``add`` the log messages, ``make`` a payload."""

    def __init__(self, cfg: LLMConfig, client: LLMClient | None, window_s: int = 1800) -> None:
        self.cfg, self.client = cfg, client
        self.window = timedelta(seconds=window_s)
        self.pilots = set(intersection_ids())
        self._events: OrderedDict[str, dict[str, Any]] = OrderedDict()  # by event id

    def add(self, msg: dict[str, Any]) -> None:
        if msg["payload"]["severity"] == "debug":
            return
        self._events[msg["message_id"]] = to_v01(msg, self.pilots)
        while len(self._events) > MAX_EVENTS:
            self._events.popitem(last=False)

    def make(self, now: datetime | None = None) -> dict[str, Any] | None:
        """``operator_briefing`` payload, or None when nothing happened."""
        now = (now or datetime.now(UTC)).astimezone(LOCAL)
        start = now - self.window
        for eid, e in list(self._events.items()):
            if datetime.fromisoformat(e["timestamp"]) < start:
                del self._events[eid]
        if not self._events:
            return None
        events = list(self._events.values())
        sheet = build_facts(events, (start.isoformat(), now.isoformat()))
        result = generate_briefing(sheet, self.cfg, self.client)
        text, provider = result.briefing, result.provider
        if provider == "template":
            text = grounded_template(sheet, self.cfg.max_alerts)
        if not validate(text, sheet).ok:  # cannot happen; never publish it if it does
            log.error("briefing failed the grounding check and is not published")
            return None
        for reason in result.provider_errors:
            log.warning("LLM not available: %s", reason)
        facts = sheet.by_id()
        alerts = [capped_severity(a, facts) for a in text.get("alerts", [])]
        body = {
            "window_start": _utc(start),
            "window_end": _utc(now),
            "provider": provider,
            "fallback": result.fallback,
            "grounded": True,
            "summary": text["summary"][:2000],
            "alerts": alerts,
            "facts": [{"fact_id": f.fact_id, "text": f.text[:1000]} for f in sheet.facts[:500]],
        }
        if provider != "template":
            body["model"] = result.model
        return body


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--env-file", type=Path, help="file with the MQTT_* and LLM_* settings")
    ap.add_argument("--interval", type=float, default=300, help="seconds between briefings")
    ap.add_argument("--window", type=int, default=1800, help="seconds of log per briefing")
    ap.add_argument("--provider", choices=PROVIDERS, help="default: LLM_PROVIDER or llm.yaml")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from corridor_ai.bridge.__main__ import password

    env = environment(args.env_file)
    for key, value in env.items():  # load_llm_config reads the process environment
        if key.startswith(("LLM_", "OLLAMA_")) and value:
            os.environ.setdefault(key, value)
    cfg = load_llm_config()
    if args.provider:
        cfg = replace(cfg, provider=args.provider)
    try:
        client = make_client(cfg)
    except LLMError as exc:
        ap.error(str(exc))
    service = BriefingService(cfg, client, args.window)
    mqtt = Client(
        MqttSettings.from_env(env), "ai", password(env, "ai"), subscriptions=("logs/+",)
    )  # fmt: skip
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    mqtt.start()
    due = time.monotonic() + args.interval
    log.info("provider %s, every %.0f s", cfg.provider, args.interval)
    try:
        while not stop.wait(0.5):
            for topic, raw in mqtt.messages():
                try:
                    service.add(parse(raw, "system_log_event"))
                except ValueError as exc:
                    log.warning("ignored a message on %s: %s", topic, exc)
            if time.monotonic() < due:
                continue
            due = time.monotonic() + args.interval
            body = service.make()
            if body is None:
                log.info("no events in the window, no briefing")
                continue
            sent = mqtt.send(
                "ai/briefing", build("operator_briefing", body, source="ai-briefing"), retain=True
            )
            log.info(
                "briefing by %s%s, %d alerts%s", body["provider"],
                " (fallback)" if body["fallback"] else "", len(body["alerts"]),
                "" if sent else ", NOT sent: no broker",
            )  # fmt: skip
    finally:
        mqtt.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
