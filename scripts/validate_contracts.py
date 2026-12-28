#!/usr/bin/env python3
"""Validate shared/contracts.

Checks:
1. every JSON Schema in shared/contracts/schemas is a valid draft 2020-12 schema;
2. every example in schemas/examples/<name>.example.json validates against
   schemas/<name>.schema.json;
3. every `intersection_id`-style enum (v0.1) matches the pilot ids in intersections.yaml;
4. v0.2: every envelope type has a payload schema and a valid example (envelope + payload), and
   the registry, the phase plans and the lane map describe the same lights.

Requires: jsonschema[format-nongpl], pyyaml.  Usage: python scripts/validate_contracts.py
"""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / "shared" / "contracts"
SCHEMAS = CONTRACTS / "schemas"
EXAMPLES = SCHEMAS / "examples"


def _intersection_enums(node, path=""):
    """Yield (path, enum) for every enum that lists intersection ids."""
    if isinstance(node, dict):
        if "enum" in node and "lozan" in node["enum"]:
            yield path, node["enum"]
        for key, value in node.items():
            yield from _intersection_enums(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _intersection_enums(value, f"{path}/{i}")


def _check_v02(registry: dict) -> list[str]:
    errors: list[str] = []
    folder = SCHEMAS / "v0.2"
    schemas = {
        p.name.removesuffix(".schema.json"): json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(folder.glob("*.schema.json"))
    }
    for name, schema in schemas.items():
        Draft202012Validator.check_schema(schema)
        if not schema["$id"].endswith(f":{name}:0.2.0"):
            errors.append(f"v0.2/{name}: unexpected $id {schema['$id']}")
    lights = registry["intersections"] + registry["network_lights"]
    ids = [light["id"] for light in lights]

    def check(where: str, name: str, data: dict) -> None:
        validator = Draft202012Validator(schemas[name], format_checker=FormatChecker())
        errors.extend(f"{where}: {e.json_path}: {e.message}" for e in validator.iter_errors(data))

    for name in schemas["envelope"]["properties"]["type"]["enum"]:
        path = folder / "examples" / f"{name}.example.json"
        if name not in schemas or not path.exists():
            errors.append(f"v0.2/{name}: missing schema or example")
            continue
        example = json.loads(path.read_text(encoding="utf-8"))
        payload = example["payload"]
        check(f"{path.name} (envelope)", "envelope", example)
        check(f"{path.name} (payload)", name, payload)
        if example["type"] != name:
            errors.append(f"{path.name}: type is {example['type']}")
        if payload.get("intersection_id", ids[0]) not in ids:
            errors.append(f"{path.name}: {payload['intersection_id']} is not in the registry")
        if name == "v2i_emergency_raw":
            check(
                f"{path.name} (frame)", "v2i_frame", json.loads(base64.b64decode(payload["frame"]))
            )
        if (payload.get("intersection") or {}).get("id", ids[0]) not in ids:
            errors.append(f"{path.name}: {payload['intersection']['id']} is not in the registry")
        print(f"ok  v0.2/{name}")

    # examples/invalid/<type>.<case>.json: each one must be rejected.
    for path in sorted((folder / "examples" / "invalid").glob("*.json")):
        name, example = path.name.split(".")[0], json.loads(path.read_text(encoding="utf-8"))
        if name not in schemas:
            errors.append(f"invalid/{path.name}: no schema {name}")
            continue
        found = [*_errors(schemas["envelope"], example)]
        if isinstance(example.get("payload"), dict):
            found += _errors(schemas[name], example["payload"])
        if not found:
            errors.append(f"invalid/{path.name}: is accepted, but must be rejected")
    print("ok  v0.2/examples/invalid")

    if len(ids) != len(set(ids)):
        errors.append("intersections.yaml: duplicate ids")
    if "cameras" in ids:  # edge/cameras/... topics must never look like edge/{id}/...
        errors.append("intersections.yaml: `cameras` is reserved and cannot be a light id")
    tls = [light["prototype_fixture_v1"]["tls_id"] for light in lights]
    if len(tls) != len(set(tls)):
        errors.append("intersections.yaml: two lights share a prototype_fixture_v1.tls_id")
    pattern = schemas["signal_command"]["properties"]["intersection_id"]["pattern"]
    for light in lights:
        pilot = light in registry["intersections"]
        if not re.fullmatch(pattern, light["id"]):
            errors.append(f"intersections.yaml: id {light['id']} does not match {pattern}")
        if light["class"] not in (("pilot",) if pilot else ("corridor", "network")):
            errors.append(f"intersections.yaml: {light['id']}: class {light['class']}")
        if light["actuation"] not in ("hil", "sim_only"):
            errors.append(f"intersections.yaml: {light['id']}: actuation {light['actuation']}")

    errors.extend(check_areas(registry, ids, pattern))

    read = lambda n: json.loads((CONTRACTS / "registry" / n).read_text("utf-8"))  # noqa: E731
    plans, lanes = read("phase_plans.json")["plans"], read("lane_map.json")["intersections"]
    if list(plans) != ids or list(lanes) != ids:
        errors.append(
            "registry/*.json: lights differ from intersections.yaml; run the export script"
        )
        return errors
    approach = schemas["queue_telemetry"]["properties"]["lanes"]["items"]["properties"]["approach"]
    for cid in ids:
        phases = plans[cid]["phases"]
        if [p["phase_id"] for p in phases] != [f"P{i + 1}" for i in range(len(phases))]:
            errors.append(f"phase_plans.json: {cid}: phase ids must be P1..Pn")
        if len(phases) < 2:
            errors.append(f"phase_plans.json: {cid}: fewer than 2 phases")
        for p in phases:
            if not 10 <= p["default_green_s"] <= 60:
                errors.append(f"phase_plans.json: {cid}/{p['phase_id']}: green outside 10-60 s")
            if not set(p["lanes"]) <= set(lanes[cid]):
                errors.append(f"phase_plans.json: {cid}/{p['phase_id']}: unknown lanes")
        for lane, item in lanes[cid].items():
            if not re.fullmatch(approach["pattern"], item["approach"]):
                errors.append(f"lane_map.json: {cid}/{lane}: approach {item['approach']}")
    print(f"ok  registry: {len(ids)} lights")
    errors.extend(_check_cameras(ids, lanes))
    return errors


def check_areas(registry: dict, ids: list[str], pattern: str) -> list[str]:
    """`areas`: unique ids that no other light uses, inside the box, simulation only."""
    errors, seen = [], set(ids)
    for area in registry.get("areas") or []:
        box, where = area["bbox"], f"intersections.yaml: area {area['id']}"
        if area["demand"] not in ("counted", "assumed"):
            errors.append(f"{where}: demand must be counted or assumed")
        for light in area["intersections"]:
            lid, loc = light["id"], light["location"]
            if lid in seen or not re.fullmatch(pattern, lid):
                errors.append(f"{where}: {lid} is a duplicate or not a valid id")
            seen.add(lid)
            if light["actuation"] != "sim_only":
                errors.append(f"{where}: {lid} must be sim_only")
            if not (
                box["lat_min"] <= loc["lat"] <= box["lat_max"]
                and box["lon_min"] <= loc["lon"] <= box["lon_max"]
            ):
                errors.append(f"{where}: {lid} lies outside the box")
    return errors


def _errors(schema: dict, data) -> list[str]:
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return [f"{e.json_path}: {e.message}" for e in validator.iter_errors(data)]


# A camera registry may name places, never where a picture comes from.
_URL_WORDS = re.compile(r"https?:|rtsp:|://|stream_url|stream_uuid", re.IGNORECASE)


def _strings(node, path=""):
    """Yield (path, text) for every key and string value."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield f"{path}/{key}", key
            yield from _strings(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _strings(value, f"{path}/{i}")
    elif isinstance(node, str):
        yield path, node


def _check_cameras(ids: list[str], lane_map: dict) -> list[str]:
    """registry/cameras.json: schema, known lights and lanes, and no stream URLs."""
    folder = CONTRACTS / "registry"
    data = json.loads((folder / "cameras.json").read_text(encoding="utf-8"))
    schema = json.loads((folder / "cameras.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = [f"cameras.json: {e}" for e in _errors(schema, data)]
    if errors:
        return errors
    cams = [c["camera_id"] for c in data["cameras"]]
    if len(cams) != len(set(cams)):
        errors.append("cameras.json: duplicate camera ids")
    for where, text in _strings(data):
        if _URL_WORDS.search(text):
            errors.append(f"cameras.json{where}: looks like a stream URL")
    for cam in data["cameras"]:
        link, cid = cam["intersection"], cam["camera_id"]
        if link and link["id"] not in ids:
            errors.append(f"cameras.json: {cid}: {link['id']} is not in the registry")
            continue
        known = lane_map.get(link["id"], {}) if link else {}
        lane_ids = [lane["lane_id"] for lane in cam["lanes"]]
        if len(lane_ids) != len(set(lane_ids)):
            errors.append(f"cameras.json: {cid}: duplicate lane ids")
        if [lane["index"] for lane in cam["lanes"]] != list(range(1, len(lane_ids) + 1)):
            errors.append(f"cameras.json: {cid}: lane indexes must be 1..n")
        for lane in cam["lanes"]:
            mapped = lane["lane_map_id"]
            if mapped is None:
                continue
            if mapped != lane["lane_id"] or mapped not in known:
                errors.append(f"cameras.json: {cid}/{lane['lane_id']}: not in lane_map.json")
            elif known[mapped]["approach"] != lane["approach"]:
                errors.append(f"cameras.json: {cid}/{mapped}: approach differs from lane_map")
    print(f"ok  registry: {len(cams)} cameras")
    return errors


def main() -> int:
    errors: list[str] = []
    registry = yaml.safe_load((CONTRACTS / "intersections.yaml").read_text(encoding="utf-8"))
    ids = [item["id"] for item in registry["intersections"]]
    if len(ids) != len(set(ids)):
        errors.append("intersections.yaml: duplicate ids")

    schema_files = sorted(SCHEMAS.glob("*.schema.json"))
    if not schema_files:
        errors.append("no schemas found")

    for schema_path in schema_files:
        name = schema_path.name.removesuffix(".schema.json")
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        try:
            Draft202012Validator.check_schema(schema)
        except Exception as exc:  # noqa: BLE001 - report any schema error
            errors.append(f"{schema_path.name}: invalid schema: {exc}")
            continue

        for enum_path, enum in _intersection_enums(schema):
            if list(enum) != ids:
                errors.append(
                    f"{schema_path.name}{enum_path}: enum {enum} != intersections.yaml ids {ids}"
                )

        example_path = EXAMPLES / f"{name}.example.json"
        if not example_path.exists():
            errors.append(f"{schema_path.name}: missing example {example_path.name}")
            continue
        example = json.loads(example_path.read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        for err in validator.iter_errors(example):
            errors.append(f"{example_path.name}: {err.json_path}: {err.message}")

        print(f"ok  {schema_path.name}")

    errors.extend(_check_v02(registry))

    if errors:
        print("\nContract validation FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print(f"\nAll {len(schema_files)} v0.1 contracts valid; pilot ids: {ids}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
