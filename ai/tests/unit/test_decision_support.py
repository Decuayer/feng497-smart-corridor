"""TASK-303 LLM decision support: facts, grounding (incl. adversarial), pipeline, clients."""

from __future__ import annotations

import copy
import dataclasses
import json
from datetime import datetime

import pytest

from corridor_ai.common.contracts import validate as validate_schema
from corridor_ai.common.log_events import build_log_event
from corridor_ai.decision_support.briefing import generate_briefing, template_briefing
from corridor_ai.decision_support.config import LLMConfig, load_llm_config
from corridor_ai.decision_support.evaluate import score
from corridor_ai.decision_support.facts import build_facts
from corridor_ai.decision_support.grounding import parse_briefing, validate
from corridor_ai.decision_support.llm_client import (
    LLMError,
    OllamaClient,
    OpenAICompatibleClient,
    make_client,
)
from corridor_ai.decision_support.synthetic_logs import retime

START = datetime(2026, 3, 16, 7, 0)
WINDOW = ("2026-03-16T07:00:00+03:00", "2026-03-16T08:30:00+03:00")


def _t(hhmm: str) -> float:
    h, m = (int(x) for x in hhmm.split(":"))
    return (h - 7) * 3600 + m * 60.0


def _log():
    e = build_log_event
    ev = [
        e("ai", "info", "emergency_request_received",
          "Priority request from ambulance ev0; route crosses 6 controlled intersections.",
          _t("07:20"), "alsancak_station", {"priority": 1}, "ev-1"),
        e("ai", "info", "preemption_started", "Pre-clearing.", _t("07:21"), "lozan", {}, "ev-1"),
        e("ai", "info", "preemption_ended", "Ended.", _t("07:22"), "lozan", {}, "ev-1"),
        e("ai", "info", "recovery_completed", "Recovered.", _t("07:23"), "lozan",
          {"recovery_s": 40.0}, "ev-1"),
        e("edge", "warning", "sensor_offline", "Camera offline.", _t("07:30"), "montro",
          {"detector_id": "montro:s"}, "sf-1"),
        e("edge", "warning", "lane_blocked", "Closed lane.", _t("07:42"), "cankaya",
          {"approach": "eastbound", "detector_id": "cankaya:eb"}, "inc-1"),
        e("ai", "warning", "queue_threshold_exceeded", "Queue.", _t("07:45"), "cankaya",
          {"approach": "eastbound", "detector_id": "cankaya:eb", "queue_vehicles": 30,
           "threshold_vehicles": 16}, "q-1"),
        e("edge", "info", "sensor_online", "Camera online.", _t("07:50"), "montro",
          {"detector_id": "montro:s"}, "sf-1"),
        e("edge", "info", "lane_cleared", "Clear.", _t("08:05"), "cankaya",
          {"approach": "eastbound"}, "inc-1"),
        e("ai", "info", "other", "Queue normal.", _t("08:10"), "cankaya",
          {"subtype": "queue_normal", "approach": "eastbound", "peak_queue_vehicles": 52,
           "duration_s": 1500}, "q-1"),
    ]  # fmt: skip
    ev[5]["lane_id"] = "J5_J6_0"
    return retime(ev, START)


@pytest.fixture
def sheet():
    return build_facts(_log(), WINDOW)


def _manifest():
    return {"incidents": [{"intersection_id": "cankaya", "kind": "lane_closure", "status": "ended",
                           "detected": True, "start_hhmm": "07:41", "end_hhmm": "08:04"}],
            "emergency_vehicles": [{"correlation_id": "ev-1"}],
            "sensor_faults": [{"intersection_id": "montro", "start_hhmm": "07:30"}]}  # fmt: skip


def _good(sheet):
    """A paraphrased, LLM-style briefing that is fully grounded."""
    f = {x.kind: x.fact_id for x in sheet.facts}
    return {
        "summary": f"Between 07:00 and 08:30 the log has 1 lane closure, 1 emergency vehicle and "
                   f"1 sensor fault [F1]. The lane closure at Çankaya started at 07:42 "
                   f"[{f['lane_closure']}].",
        "alerts": [
            {"intersection_id": "cankaya", "severity": "warning", "time_range": "07:42-08:05",
             "fact_ids": [f["lane_closure"], f["congestion"]],
             "text": f"Lane closed on the eastbound approach of Cankaya for 23 min "
                     f"[{f['lane_closure']}]; the queue there peaked at 52 vehicles "
                     f"[{f['congestion']}]."},
            {"intersection_id": "lozan", "severity": "info", "time_range": "07:20-07:22",
             "fact_ids": [f["emergency"]],
             "text": f"Ambulance ev0 got signal preemption; queues recovered within 40 s "
                     f"[{f['emergency']}]."},
        ],
    }  # fmt: skip


# ------------------------------------------------------------------ facts
def test_events_are_schema_valid_and_synthetic():
    for e in _log():
        validate_schema("system_log_event", e)
        assert e["synthetic"] is True and e["timestamp"].endswith("+03:00")


def test_fact_sheet_pairs_events(sheet):
    kinds = [f.kind for f in sheet.facts]
    assert kinds == ["log_window", "emergency", "sensor_fault", "lane_closure", "congestion"]
    assert [f.fact_id for f in sheet.facts] == ["F1", "F2", "F3", "F4", "F5"]
    inc = sheet.facts[3]
    assert (inc.intersection_ids, inc.start, inc.end) == (("cankaya",), "07:42", "08:05")
    assert inc.numbers == {"duration_min": 23} and len(inc.event_ids) == 2
    cong = sheet.facts[4]
    assert cong.numbers == {"peak_queue_vehicles": 52, "duration_min": 25}
    assert sheet.facts[1].numbers["max_recovery_s"] == 40
    assert sheet.facts[0].numbers["lane_closures"] == 1 and sheet.window == ("07:00", "08:30")
    assert "F4 | lane_closure | cankaya | 07:42-08:05" in sheet.render()


def test_uncleared_incident_is_ongoing():
    ev = [e for e in _log() if e["event_type"] != "lane_cleared"]
    f = next(x for x in build_facts(ev, WINDOW).facts if x.kind == "lane_closure")
    assert f.ongoing and f.end is None and "not cleared" in f.text


# -------------------------------------------------------------- grounding
def test_template_and_good_briefing_pass(sheet):
    assert validate(template_briefing(sheet), sheet).ok
    rep = validate(json.dumps(_good(sheet)), sheet)
    assert rep.ok, rep.errors + rep.format_errors
    assert rep.checked["places"] >= 3 and rep.checked["numbers"] >= 3


def _mutate(sheet, path, value):
    b = copy.deepcopy(_good(sheet))
    if path == "summary":
        b["summary"] += value
    else:
        k, key = path
        if key == "text":
            b["alerts"][k]["text"] += value
        else:
            b["alerts"][k][key] = value
    return validate(b, sheet)


@pytest.mark.parametrize("path,value,needle", [
    ("summary", " Traffic also backed up in Bornova [F1].", "bornova"),
    ("summary", " Ataturk Boulevard was jammed [F4].", "Ataturk Boulevard"),
    ((0, "text"), " It began at 07:50 [F4].", "time 07:50"),
    ((0, "text"), " About 45 vehicles were affected [F4].", "number 45"),
    ((0, "text"), " See also [F99].", "F99 does not exist"),
    ((0, "intersection_id"), "lozan", "'lozan' is not in its cited facts"),
    ((0, "intersection_id"), "bornova_square", "not a pilot intersection"),
    ((0, "time_range"), "07:30-08:05", "time_range time 07:30"),
    ((0, "text"), " A crash caused the closure [F4].", "'crash' (accident)"),
    ((0, "text"), " Two people were injured [F4].", "'injured'"),
    ((0, "text"), " A fire was reported [F4].", "'fire'"),
    ((1, "text"), " Lozan and Montrö were preempted [F2].", "'montro'"),
    ("summary", " On 2026-03-15 [F1].", "date 2026-03-15"),
], ids=["bornova", "invented_road", "wrong_time", "uncited_number", "unknown_fact",
        "wrong_intersection_field", "invented_intersection_id", "wrong_time_range",
        "accident_vs_closure", "injuries", "fire", "place_not_in_cited_fact",
        "wrong_date"])  # fmt: skip
def test_adversarial_outputs_are_rejected(sheet, path, value, needle):
    rep = _mutate(sheet, path, value)
    assert not rep.ok
    assert any(needle in e for e in rep.errors), rep.errors


def test_fire_truck_is_not_a_fire(sheet):
    assert _mutate(
        sheet,
        (1, "text"),
        " The fire truck passed Lozan [F2].",
    ).ok


def test_plural_and_lowercase_context_is_not_a_place(sheet):
    """Regression: "Alsancak Station and five other intersections" is not a road name."""
    rep = _mutate(sheet, (1, "text"), " Lozan and other intersections were affected [F2].")
    assert rep.ok, rep.errors
    assert not _mutate(sheet, (1, "text"), " Lozan junction and Gazi Street [F2].").ok


def test_format_errors(sheet):
    assert validate("not json at all", sheet).format_errors
    b = _good(sheet)
    b["summary"] = "No citation here."
    assert any("cite" in e for e in validate(b, sheet).format_errors)
    b = _good(sheet)
    b["alerts"][0]["severity"] = "urgent"
    b["alerts"][0]["time_range"] = "morning"
    rep = validate(b, sheet)
    assert len(rep.format_errors) == 2 and not rep.ok
    assert parse_briefing('```json\n{"summary": "x"}\n```') == {"summary": "x"}


# --------------------------------------------------------------- pipeline
class FakeClient:
    name, model = "fake", "fake-1"

    def __init__(self, outputs):
        self.outputs, self.calls = list(outputs), []

    def complete(self, messages):
        self.calls.append(messages)
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def test_retry_with_errors_then_success(sheet):
    bad = _good(sheet)
    bad["summary"] += " Bornova too [F1]."
    client = FakeClient([json.dumps(bad), json.dumps(_good(sheet))])
    res = generate_briefing(sheet, LLMConfig(provider="ollama", model="x"), client)
    assert res.attempts == 2 and not res.fallback and res.provider == "fake"
    assert res.final_report.ok and not res.first_attempt_ok
    assert "bornova" in client.calls[1][-1]["content"]  # errors fed back
    assert client.calls[1][-2]["role"] == "assistant"


def test_fallback_to_template_after_failed_retry(sheet):
    bad = json.dumps({"summary": "Fire at Bornova [F1].", "alerts": []})
    res = generate_briefing(sheet, LLMConfig(provider="ollama", model="x"),
                            FakeClient([bad, bad]))  # fmt: skip
    assert res.fallback and res.provider == "template" and res.attempts == 2
    assert res.final_report.ok and res.briefing == template_briefing(sheet)


def test_fallback_on_provider_error(sheet):
    res = generate_briefing(sheet, LLMConfig(provider="ollama", model="x"),
                            FakeClient([LLMError("cannot reach localhost:11434")]))  # fmt: skip
    assert res.fallback and res.provider_errors and res.final_report.ok


# ---------------------------------------------------------------- clients
def test_ollama_payload_and_response():
    seen = {}

    def transport(url, payload, headers, timeout):
        seen.update(url=url, payload=payload, headers=headers)
        return {"message": {"role": "assistant", "content": "{}"}}

    cfg = LLMConfig(provider="ollama", model="m:3b", think=False)
    assert OllamaClient(cfg, transport).complete([{"role": "user", "content": "x"}]) == "{}"
    assert seen["url"] == "http://localhost:11434/api/chat"
    p = seen["payload"]
    assert p["format"] == "json" and p["stream"] is False and p["think"] is False
    assert p["options"]["temperature"] == 0.0 and p["model"] == "m:3b" and not seen["headers"]


def test_openai_compatible_needs_explicit_base_and_uses_env_key(monkeypatch):
    with pytest.raises(LLMError, match="LLM_API_BASE"):
        OpenAICompatibleClient(LLMConfig(provider="openai_compatible", model="m"))
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    seen = {}

    def transport(url, payload, headers, timeout):
        seen.update(url=url, headers=headers, payload=payload)
        return {"choices": [{"message": {"content": "{}"}}]}

    cfg = LLMConfig(provider="openai_compatible", model="m", api_base="http://localhost:1234/v1")
    assert OpenAICompatibleClient(cfg, transport).complete([]) == "{}"
    assert seen["url"] == "http://localhost:1234/v1/chat/completions"
    assert seen["headers"] == {"Authorization": "Bearer test-key"}
    assert seen["payload"]["response_format"] == {"type": "json_object"}


def test_make_client_and_missing_model():
    assert make_client(LLMConfig(provider="template")) is None
    with pytest.raises(LLMError, match="LLM_MODEL"):
        make_client(LLMConfig(provider="ollama", model=None))


def test_config_defaults_env_and_no_keys_in_yaml(monkeypatch, tmp_path):
    for k in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_BASE", "OLLAMA_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    cfg = load_llm_config()
    assert cfg.provider == "ollama" and cfg.api_base is None and cfg.temperature == 0
    assert cfg.synthetic.n_scenarios == 20
    monkeypatch.setenv("LLM_PROVIDER", "template")
    monkeypatch.setenv("LLM_MODEL", "abc")
    assert dataclasses.astuple(load_llm_config())[:2] == ("template", "abc")
    bad = tmp_path / "llm.yaml"
    bad.write_text("provider: ollama\napi_key: sk-123\n")
    with pytest.raises(ValueError, match="LLM_API_KEY"):
        load_llm_config(bad)
    bad.write_text("provider: ollama\nfoo: 1\n")
    with pytest.raises(ValueError, match="unknown"):
        load_llm_config(bad)


# ---------------------------------------------------------------- scoring
def test_score_recall_and_false_alerts(sheet):
    s = score(sheet, template_briefing(sheet), _manifest())
    assert (s["incidents_reported"], s["kind_correct"], s["false_incident_alerts"]) == (1, 1, 0)
    assert (s["evs_reported"], s["sensor_faults_reported"]) == (1, 1)
    b = _good(sheet)
    b["alerts"] = [b["alerts"][1]]  # incident left out
    assert score(sheet, b, _manifest())["incidents_reported"] == 0
    b = _good(sheet)  # corridor-wide count alert is not an incident claim
    count_alert = {"intersection_id": None, "severity": "info", "time_range": "07:00-08:30",
                   "fact_ids": ["F1"], "text": "0 accidents, 1 lane closure [F1]."}  # fmt: skip
    b["alerts"].append(count_alert)
    assert score(sheet, b, _manifest())["false_incident_alerts"] == 0
    b = _good(sheet)
    b["alerts"][0]["intersection_id"] = "lozan"  # grounded elsewhere, wrong place for the GT
    s = score(sheet, b, _manifest())
    assert s["incidents_reported"] == 0 and s["false_incident_alerts"] == 1


# ---------------------------------------------------------- forecast alerts
def _log_with_forecast():
    e = build_log_event("ai", "warning", "forecast_alert",
                        "Density expected to exceed 40 veh/km/lane within 15 min.", _t("07:35"),
                        "basmane", {"detector_id": "basmane:eb", "approach": "eastbound",
                                    "probability_pct": 72, "threshold": 40.0, "horizon_min": 15,
                                    "density_now": 31.0}, "fc-1")  # fmt: skip
    return build_facts(_log()[:5] + retime([e], START) + _log()[5:], WINDOW)


def test_forecast_alert_fact_template_and_grounding():
    sheet = _log_with_forecast()
    fc = next(f for f in sheet.facts if f.kind == "forecast")
    assert fc.numbers == {"probability_pct": 72, "threshold": 40.0, "horizon_min": 15,
                          "density_now": 31.0}  # fmt: skip
    assert (fc.start, fc.end) == ("07:35", "07:50") and fc.intersection_ids == ("basmane",)
    assert sheet.facts[0].numbers["forecast_alerts"] == 1
    b = template_briefing(sheet)
    assert validate(b, sheet).ok
    assert any(fc.fact_id in a["fact_ids"] for a in b["alerts"])
    inc = next(f for f in sheet.facts if f.kind == "lane_closure")
    good = {"summary": "One forecast alert [F1].", "alerts": [
        {"intersection_id": "basmane", "severity": "warning", "time_range": "07:35-07:50",
         "fact_ids": [fc.fact_id], "text": f"Basmane eastbound is expected to exceed 40 "
         f"veh/km/lane within 15 min (probability 72 %) [{fc.fact_id}]."}]}  # fmt: skip
    assert validate(good, sheet).ok, validate(good, sheet).errors
    bad = {"summary": "Lane closure [F1].", "alerts": [
        {"intersection_id": "cankaya", "severity": "warning", "time_range": "07:42-08:05",
         "fact_ids": [inc.fact_id],
         "text": f"Cankaya is predicted to jam [{inc.fact_id}]."}]}  # fmt: skip
    assert any("forecast" in e for e in validate(bad, sheet).errors)
    man = _manifest() | {"forecast_alerts": [{"correlation_id": "fc-1"}]}
    assert score(sheet, b, man)["forecast_alerts_reported"] == 1
