"""Our generated messages must validate against the shared JSON Schemas (DRAFT v0.2.0)."""

import base64
import json
import sys
import uuid
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "shared" / "contracts" / "schemas" / "v0.2"
pytestmark = pytest.mark.skipif(not SCHEMAS.is_dir(), reason="shared/contracts not found")

sys.path.insert(0, str(ROOT / "backend" / "simulator"))
sys.path.insert(0, str(ROOT / "backend"))

import fake_edge  # noqa: E402
from app import demo  # noqa: E402
from app.registry import LIGHTS, PILOTS  # noqa: E402


def validator(name: str):
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())


def validate(msg: dict, type_: str) -> None:
    validator("envelope").validate(msg)
    assert msg["type"] == type_
    validator(type_).validate(msg["payload"])


def test_pilot_ids_match_the_v01_schema_enum():
    v01 = json.loads((SCHEMAS.parent / "queue_telemetry.schema.json").read_text(encoding="utf-8"))
    assert v01["properties"]["intersection_id"]["enum"] == list(PILOTS)


@pytest.mark.parametrize("make", [demo.queue_message, fake_edge.queue_message])
def test_queue_messages_validate(make):
    for iid in LIGHTS:
        msg = make(iid, 12.0, 1.0)
        validate(msg, "queue_telemetry")
        assert {x["lane_id"] for x in msg["payload"]["lanes"]} == set(LIGHTS[iid]["lanes"])


@pytest.mark.parametrize("make", [demo.emergency_message, fake_edge.emergency_message])
def test_emergency_messages_validate(make):
    rid = str(uuid.uuid4())
    for step in range(len(PILOTS) + 1):
        msg = make(rid, step, step, bytes(32), cancel=step == len(PILOTS))
        validate(msg, "v2i_emergency_raw")
        validator("v2i_frame").validate(json.loads(base64.b64decode(msg["payload"]["frame"])))
        assert msg["correlation_id"] == rid


def test_status_messages_validate():
    for status, reason in (("online", "heartbeat"), ("offline", "last_will")):
        validate(fake_edge.status_message("lozan", status, reason), "device_status")
