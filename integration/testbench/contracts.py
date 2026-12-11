"""v0.2 messages and the light registry, read from shared/contracts."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker

CONTRACTS = Path(
    os.getenv("CONTRACTS_DIR") or Path(__file__).resolve().parents[2] / "shared" / "contracts"
)
VERSION = "0.2.0"


@cache
def _validator(name: str) -> Draft202012Validator:
    path = CONTRACTS / "schemas" / "v0.2" / f"{name}.schema.json"
    return Draft202012Validator(json.loads(path.read_text("utf-8")), format_checker=FormatChecker())


def check(name: str, data: Any) -> None:
    error = next(_validator(name).iter_errors(data), None)
    if error is not None:
        raise ValueError(f"{name}: {error.json_path}: {error.message[:200]}")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def build(
    type_: str, payload: dict[str, Any], source: str, correlation_id: str | None = None
) -> dict[str, Any]:
    message_id = str(uuid.uuid4())
    msg = {
        "message_id": message_id,
        "schema_version": VERSION,
        "type": type_,
        "source": source,
        "timestamp": utc_now(),
        "correlation_id": correlation_id or message_id,
        "synthetic": True,
        "payload": payload,
    }
    check("envelope", msg)
    check(type_, payload)
    return msg


def parse(raw: bytes | str, type_: str) -> dict[str, Any]:
    """The validated message. Raises ValueError for anything else."""
    msg = json.loads(raw)
    check("envelope", msg)
    if msg["type"] != type_:
        raise ValueError(f"expected {type_}, got {msg['type']}")
    check(type_, msg["payload"])
    return msg


@dataclass(frozen=True)
class Phase:
    lanes: frozenset[str]
    default_green_s: float


@dataclass(frozen=True)
class Light:
    id: str
    location: dict[str, float]
    phases: dict[str, Phase]

    def conflict(self, a: str, b: str) -> bool:
        """ASSUMPTION: two lanes may be green together only if some phase of the plan does it.

        Tolga's conflict matrix replaces this when it exists.
        """
        return a != b and not any({a, b} <= p.lanes for p in self.phases.values())


def pilots() -> dict[str, Light]:
    reg = yaml.safe_load((CONTRACTS / "intersections.yaml").read_text("utf-8"))
    plans = json.loads((CONTRACTS / "registry" / "phase_plans.json").read_text("utf-8"))["plans"]
    return {
        e["id"]: Light(
            e["id"],
            {k: float(e["location"][k]) for k in ("lat", "lon")},
            {
                p["phase_id"]: Phase(frozenset(p["lanes"]), float(p["default_green_s"]))
                for p in plans[e["id"]]["phases"]
            },
        )
        for e in reg["intersections"]
    }
