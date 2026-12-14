"""Read and write v0.2 contract messages (shared/contracts): envelope + typed payload."""

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from pydantic import BaseModel

from .contracts import PAYLOADS
from .contracts.models import Envelope
from .registry import require_light

SCHEMA_VERSION = "0.2.0"


class Message(NamedTuple):
    env: Envelope
    body: BaseModel


def parse(payload: bytes | str, expected_type: str) -> Message:
    """Validate a message. Raises ValueError (pydantic's ValidationError is one).

    Strict mode: no type coercion, so "7" is not accepted as a number. Ids are checked against
    the registry because the schema only checks their form.
    """
    env = Envelope.model_validate_json(payload, strict=True)
    if env.type != expected_type:
        raise ValueError(f"expected a {expected_type} message, got {env.type}")
    if env.timestamp.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be UTC")
    body = PAYLOADS[env.type].model_validate_json(json.dumps(env.payload), strict=True)
    ids = [getattr(body, f, None) for f in ("intersection_id", "approaching_intersection_id")]
    ids += [r.root for r in getattr(body, "route_intersection_ids", None) or []]
    if (link := getattr(body, "intersection", None)) is not None:  # camera messages
        ids.append(link.id)
    for iid in ids:
        if iid is not None:
            require_light(iid)
    return Message(env, body)


def build(
    type_: str,
    payload: dict | BaseModel,
    *,
    source: str = "backend",
    correlation_id: str | uuid.UUID | None = None,
    sim_time_s: float | None = None,
    synthetic: bool = False,
) -> dict:
    """A complete message, ready for json.dumps. A chain starts with its own message_id."""
    if isinstance(payload, BaseModel):
        payload = payload.model_dump(mode="json", exclude_none=True)
    message_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    msg = {
        "message_id": message_id,
        "schema_version": SCHEMA_VERSION,
        "type": type_,
        "source": source,
        "timestamp": now.replace("+00:00", "Z"),
        "correlation_id": str(correlation_id or message_id),
        "payload": payload,
    }
    if sim_time_s is not None:
        msg["sim_time_s"] = sim_time_s
    if synthetic:
        msg["synthetic"] = True
    return msg
