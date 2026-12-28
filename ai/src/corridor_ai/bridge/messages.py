"""v0.2 contract messages (envelope + payload) and the light registry.

The rest of ai/ works with v0.1 dictionaries and SUMO ids (offline files). Only this package
speaks v0.2: real UTC timestamps, simulation time in ``sim_time_s``, registry ids, ``P1``... .
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from corridor_ai.common.paths import CONTRACTS_DIR

VERSION = "0.2.0"


@cache
def _validator(name: str) -> Draft202012Validator:
    path = CONTRACTS_DIR / "schemas" / "v0.2" / f"{name}.schema.json"
    return Draft202012Validator(json.loads(path.read_text("utf-8")), format_checker=FormatChecker())


def _check(name: str, data: Any) -> None:
    error = next(_validator(name).iter_errors(data), None)
    if error is not None:
        raise ValueError(f"{name}: {error.json_path}: {error.message[:200]}")


def build(
    type_: str,
    payload: dict[str, Any],
    *,
    source: str = "ai-bridge",
    correlation_id: str | None = None,
    sim_time_s: float | None = None,
) -> dict[str, Any]:
    """A validated message. Everything the bridge sends is synthetic: the world is SUMO."""
    message_id = str(uuid.uuid4())
    msg: dict[str, Any] = {
        "message_id": message_id,
        "schema_version": VERSION,
        "type": type_,
        "source": source,
        "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "correlation_id": correlation_id or message_id,
        "synthetic": True,
        "payload": payload,
    }
    if sim_time_s is not None:
        msg["sim_time_s"] = float(sim_time_s)
    _check("envelope", msg)
    _check(type_, payload)
    return msg


def parse(raw: bytes | str, type_: str) -> dict[str, Any]:
    """The validated message. Raises ValueError for anything else."""
    msg = json.loads(raw)
    _check("envelope", msg)
    if msg["type"] != type_:
        raise ValueError(f"expected {type_}, got {msg['type']}")
    _check(type_, msg["payload"])
    return msg


# ---- registry ------------------------------------------------------------------------------
@dataclass(frozen=True)
class Lane:
    lane_id: str  # camera lane id
    approach: str
    sumo_lane: str


@dataclass(frozen=True)
class Light:
    id: str
    tls_id: str
    pilot: bool
    phase_ids: tuple[str, ...]  # index = PhaseMachine phase
    lanes: tuple[Lane, ...]


def twin_tls(entry: dict[str, Any]) -> str:
    """SUMO id of a registry light in izmir_twin_v2 and v3 (mostly the same as in v1)."""
    return (entry.get("izmir_twin_v2") or entry["prototype_fixture_v1"])["tls_id"]


def load_lights() -> dict[str, Light]:
    """TLS id in izmir_twin_v2 and v3 -> light."""
    reg = yaml.safe_load((CONTRACTS_DIR / "intersections.yaml").read_text("utf-8"))
    folder = CONTRACTS_DIR / "registry"
    plans = json.loads((folder / "phase_plans.json").read_text("utf-8"))["plans"]
    lanes = json.loads((folder / "lane_map.json").read_text("utf-8"))["intersections"]
    out = {}
    for e in reg["intersections"] + reg["network_lights"]:
        phases = sorted(plans[e["id"]]["phases"], key=lambda p: p["sumo_index"])
        tls = twin_tls(e)
        out[tls] = Light(
            id=e["id"],
            tls_id=tls,
            pilot=e["class"] == "pilot",
            phase_ids=tuple(p["phase_id"] for p in phases),
            lanes=tuple(
                Lane(k, v["approach"], v["sumo_lane_id"]) for k, v in lanes[e["id"]].items()
            ),
        )
    return out


# ---- v0.1 <-> v0.2 -------------------------------------------------------------------------
def log_event_payload(event: dict[str, Any], lights: dict[str, Light]) -> dict[str, Any]:
    """v0.1 ``system_log_event`` -> v0.2 payload, with a registry id for every light."""
    out = {k: event[k] for k in ("severity", "event_type", "message", "lane_id") if k in event}
    data = dict(event.get("data") or {})
    iid = event.get("intersection_id")
    tls = data.pop("tls_id", None)  # lights that v0.1 could not name
    if iid is None and tls in lights:
        iid = lights[tls].id
    if iid is not None:
        out["intersection_id"] = iid
    if data:
        out["data"] = data
    return {"component": event["source"], **out}


def request_to_v01(msg: dict[str, Any], sumo_vehicle_id: str) -> dict[str, Any]:
    """Verified v0.2 ``emergency_request`` -> the form PreemptionManager accepts."""
    p = msg["payload"]
    return {
        "schema_version": "0.1.0",
        "request_id": p["request_id"],
        "timestamp": msg["timestamp"],
        "vehicle_id": p["vehicle_id"],
        "vehicle_type": p["vehicle_type"],
        "request_type": p["request_type"],
        "priority": p.get("priority", 1),
        "source": "simulation" if p["channel"] == "simulation" else "manual",
        "auth": {"verified": p["auth"]["verified"], "method": "hmac_sha256"},
        "sim": {"sumo_vehicle_id": sumo_vehicle_id},
    }
