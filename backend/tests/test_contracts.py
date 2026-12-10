"""Our generated messages must validate against the shared JSON Schemas (DRAFT v0.1.0)."""

import json
import sys
import uuid
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "shared" / "contracts" / "schemas"
pytestmark = pytest.mark.skipif(not SCHEMAS.is_dir(), reason="shared/contracts not found")

sys.path.insert(0, str(ROOT / "backend" / "simulator"))
sys.path.insert(0, str(ROOT / "backend"))

import fake_edge  # noqa: E402
from app import demo  # noqa: E402
from app.models import INTERSECTION_IDS  # noqa: E402


def validator(name: str):
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())


def test_intersection_ids_match_schema_enum():
    enum = json.loads((SCHEMAS / "queue_telemetry.schema.json").read_text(encoding="utf-8"))
    assert set(enum["properties"]["intersection_id"]["enum"]) == set(INTERSECTION_IDS)


@pytest.mark.parametrize("make", [demo.queue_message, fake_edge.queue_message])
def test_queue_messages_validate(make):
    v = validator("queue_telemetry")
    for iid in INTERSECTION_IDS:
        v.validate(make(iid, 12.0, 1.0))


@pytest.mark.parametrize("make", [demo.emergency_message, fake_edge.emergency_message])
def test_emergency_messages_validate(make):
    v = validator("emergency_request")
    rid = str(uuid.uuid4())
    for step in range(len(INTERSECTION_IDS) + 1):
        v.validate(make(rid, step, cancel=step == len(INTERSECTION_IDS)))
