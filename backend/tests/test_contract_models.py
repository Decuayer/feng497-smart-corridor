"""The generated Pydantic models agree with the v0.2 JSON Schemas."""

import base64
import json
from pathlib import Path

import pytest
from app.contracts import PAYLOADS, models
from pydantic import ValidationError

CONTRACTS = Path(__file__).resolve().parents[2] / "shared" / "contracts"
EXAMPLES = sorted((CONTRACTS / "schemas" / "v0.2" / "examples").glob("*.json"))
INVALID = sorted((CONTRACTS / "schemas" / "v0.2" / "examples" / "invalid").glob("*.json"))
REGISTRY = Path(models.__file__).with_name("registry.json")


def load(path: Path):
    """(payload model, raw payload) of an example, after checking its envelope."""
    env = models.Envelope.model_validate_json(path.read_text(encoding="utf-8"), strict=True)
    return PAYLOADS[env.type], env.payload


def test_every_message_type_has_a_model():
    schema = json.loads(
        (CONTRACTS / "schemas" / "v0.2" / "envelope.schema.json").read_text("utf-8")
    )
    assert list(PAYLOADS) == schema["properties"]["type"]["enum"]
    assert len(EXAMPLES) == len(PAYLOADS)


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name.split(".")[0])
def test_examples_parse_and_unknown_fields_are_rejected(path):
    model, payload = load(path)
    model.model_validate_json(json.dumps(payload), strict=True)
    with pytest.raises(ValidationError):
        model.model_validate_json(json.dumps({**payload, "surprise": 1}), strict=True)


@pytest.mark.parametrize(
    "field, value",
    [
        ("message_id", "abc"),
        ("schema_version", "0.1.0"),
        ("timestamp", "2026-12-10T10:00:00"),  # no time zone
        ("type", "unknown"),
        ("source", "Not A Client"),
    ],
)
def test_bad_envelopes_are_rejected(field, value):
    env = json.loads(EXAMPLES[0].read_text(encoding="utf-8"))
    with pytest.raises(ValidationError):
        models.Envelope.model_validate_json(json.dumps({**env, field: value}), strict=True)


@pytest.mark.parametrize(
    "change",
    [
        {"transition": {"yellow_s": 6, "all_red_s": 1}},
        {"transition": {"yellow_s": 3, "all_red_s": 0}},
        {"target_phase": {"phase_id": "P1", "green_duration_s": 9}},
        {"target_phase": {"phase_id": "P1", "green_duration_s": 61}},
        {"target_phase": {"phase_id": "0", "green_duration_s": 10}},
        {"command_id": "x"},
    ],
)
def test_unsafe_signal_commands_are_rejected(change):
    model, payload = load(next(p for p in EXAMPLES if p.name.startswith("signal_command")))
    with pytest.raises(ValidationError):
        model.model_validate_json(json.dumps({**payload, **change}), strict=True)


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.stem)
def test_invalid_examples_are_rejected(path):
    raw = json.loads(path.read_text(encoding="utf-8"))
    with pytest.raises(ValidationError):
        models.Envelope.model_validate_json(json.dumps(raw), strict=True)
        PAYLOADS[path.name.split(".")[0]].model_validate_json(
            json.dumps(raw["payload"]), strict=True
        )


def test_camera_counts_keep_null_and_need_every_class():
    """null = the model cannot detect the class; it must survive and never become 0."""
    model, payload = load(next(p for p in EXAMPLES if p.name.startswith("camera_observation")))
    obs = model.model_validate_json(json.dumps(payload), strict=True)
    assert obs.counts_by_class.ambulance is None and obs.counts_by_class.fire_truck is None
    dumped = obs.model_dump(mode="json")["counts_by_class"]
    assert dumped["ambulance"] is None and dumped["car"] == payload["counts_by_class"]["car"]
    counts = dict(payload["counts_by_class"])
    del counts["ambulance"]  # a missing key is not "not detectable"
    with pytest.raises(ValidationError):
        model.model_validate_json(json.dumps({**payload, "counts_by_class": counts}), strict=True)


def test_v2i_frame_content():
    _, payload = load(next(p for p in EXAMPLES if p.name.startswith("v2i")))
    frame = models.V2iFrame.model_validate_json(base64.b64decode(payload["frame"]), strict=True)
    assert frame.vehicle_id == payload["key_id"]


def test_registry_lists_pilots_and_network_lights():
    lights = json.loads(REGISTRY.read_text(encoding="utf-8"))["intersections"]
    by_class = {c: [x for x in lights if x["class"] == c] for c in ("pilot", "corridor", "network")}
    assert [len(v) for v in by_class.values()] == [6, 6, 12]
    assert {x["actuation"] for x in by_class["pilot"]} == {"hil"}
    assert all(x["actuation"] == "sim_only" for x in lights if x["class"] != "pilot")
    assert all(len(x["phases"]) >= 2 for x in lights)
