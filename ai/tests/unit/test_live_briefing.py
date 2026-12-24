"""Operator briefing from live v0.2 log messages. No broker and no language model."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from corridor_ai.bridge.briefing import BriefingService
from corridor_ai.bridge.messages import build
from corridor_ai.decision_support.config import LLMConfig
from corridor_ai.decision_support.llm_client import LLMError

TRIP = "0b7d3f52-1e44-4b8a-a1c9-5d2e7f9a1b30"
OUTAGE = "1c9e5f10-2b7a-4d6e-8f01-92a3b4c5d6e7"
NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)  # 12:00 in Izmir


def event(minutes_ago, event_type, message, component="ai", severity="info", corr=None, **payload):
    body = {
        "component": component,
        "severity": severity,
        "event_type": event_type,
        "message": message,
        **payload,
    }
    msg = build("system_log_event", body, correlation_id=corr)
    when = NOW - timedelta(minutes=minutes_ago)
    return {**msg, "timestamp": when.isoformat().replace("+00:00", "Z")}


LOG = [
    event(20, "emergency_request_received", "Verified ambulance request from ambulance-sim-01",
          "backend", corr=TRIP, intersection_id="konak_pier"),
    event(20, "preemption_started", "Pre-clearing for ambulance ev0: ETA 12 s, 3 vehicles.",
          corr=TRIP, intersection_id="lozan"),
    event(19, "preemption_ended", "Preemption ended (passed) after 25 s", corr=TRIP,
          intersection_id="lozan", data={"duration_s": 25.0}),
    event(15, "sensor_offline", "cam-7 is offline (last_will)", "backend", "warning", OUTAGE,
          intersection_id="cankaya", data={"detector_id": "cam-7"}),
    event(10, "sensor_online", "cam-7 is back online", "backend", "info", OUTAGE,
          intersection_id="cankaya", data={"detector_id": "cam-7"}),
    event(8, "signal_command_rejected",
          "Signal command rejected: transition.yellow_s: Input should be 3", "backend", "warning",
          intersection_id="montro"),
    event(5, "link_lost", "Backend link lost.", severity="warning"),
    event(4, "queue_threshold_exceeded", "Queue of 30 halting vehicles", severity="warning",
          intersection_id="basmane", data={"approach": "north-east", "queue_vehicles": 30}),
    event(3, "other", "Pre-clear released at Gazi Bulvari", severity="warning",
          intersection_id="sair_esref_x_hurriyet"),
    event(2, "signal_command_issued", "P1 requested", "backend", "debug"),
    event(45, "link_lost", "Too old for the window.", severity="warning"),
]  # fmt: skip


def service(client=None, log=LOG):
    s = BriefingService(LLMConfig(provider="template"), client)
    for msg in log:
        s.add(msg)
    return s


def test_template_briefing_from_the_live_log():
    body = service().make(NOW)
    build("operator_briefing", body)  # follows the contract
    assert body["provider"] == "template" and body["fallback"] is False
    assert (body["window_start"], body["window_end"]) == (
        "2026-12-10T08:30:00Z",
        "2026-12-10T09:00:00Z",
    )
    text = json.dumps(body, ensure_ascii=False)
    assert "ambulance-sim-01" in text and "11:40" in text  # local time
    assert "(5 min)" in text  # outage paired through its correlation id
    assert "Too old" not in text and "P1 requested" not in text
    places = {a.get("intersection_id") for a in body["alerts"]}
    assert {"lozan", "cankaya", "montro", "basmane"} <= places


def test_an_alert_that_cannot_be_grounded_is_left_out():
    body = service().make(NOW)
    assert any("Gazi Bulvari" in f["text"] for f in body["facts"])
    assert not any("Gazi Bulvari" in a["text"] for a in body["alerts"])


class FakeLLM:
    name, model = "ollama", "fake"

    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def complete(self, _messages):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return json.dumps(self.answer)


def test_grounded_model_text_is_published():
    llm = FakeLLM({"summary": "One emergency vehicle passed the corridor [F2].", "alerts": []})
    body = service(llm).make(NOW)
    assert (body["provider"], body["model"], body["fallback"]) == ("ollama", "fake", False)


def test_a_model_cannot_exaggerate_the_severity():
    def alert(fact_id, text):
        return {"intersection_id": None, "severity": "critical", "time_range": "11:40",
                "fact_ids": [fact_id], "text": f"{text} [{fact_id}]."}  # fmt: skip

    alerts = [alert("F2", "Emergency vehicle at 11:40")]
    body = service(FakeLLM({"summary": "See the log [F1].", "alerts": alerts})).make(NOW)
    assert body["provider"] == "ollama"
    assert [a["severity"] for a in body["alerts"]] == ["info"]


@pytest.mark.parametrize(
    "answer",
    [
        {"summary": "Two accidents and a fire at Bornova [F1].", "alerts": []},
        LLMError("connection refused"),
    ],
)
def test_invented_text_or_no_model_gives_the_template(answer):
    body = service(FakeLLM(answer)).make(NOW)
    assert (body["provider"], body["fallback"]) == ("template", True)
    assert "Bornova" not in json.dumps(body)
    build("operator_briefing", body)


def test_no_events_no_briefing():
    assert service(log=[]).make(NOW) is None
    assert service(log=[LOG[-1]]).make(NOW) is None


def test_one_outage_is_one_alert_not_one_per_light():
    def fallback(minutes_ago, light, severity="warning"):
        text = "Controller runs its local Webster plan"
        return event(minutes_ago, "fallback_webster_engaged", text, "backend", severity,
                     intersection_id=light)  # fmt: skip

    log = [fallback(25, "konak_pier", "info")]  # the normal start of a controller
    log += [fallback(10, light) for light in ("lozan", "montro", "basmane")]
    body = service(log=log).make(NOW)
    assert len(body["alerts"]) == 1
    alert = body["alerts"][0]
    assert alert["severity"] == "warning" and "Lozan, Montrö, Basmane" in alert["text"]
    assert "fallback_webster" not in json.dumps(body["alerts"])
    assert len(service(log=log + [fallback(3, "lozan")]).make(NOW)["alerts"]) == 2
