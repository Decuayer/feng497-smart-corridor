"""The lights of shared/contracts/intersections.yaml and the IZUM cameras of
registry/cameras.json (generated copy of both: contracts/registry.json)."""

import json
from pathlib import Path

REGISTRY: dict = json.loads(
    (Path(__file__).parent / "contracts" / "registry.json").read_text(encoding="utf-8")
)
LIGHTS: dict[str, dict] = {light["id"]: light for light in REGISTRY["intersections"]}
PILOTS: tuple[str, ...] = tuple(i for i, light in LIGHTS.items() if light["class"] == "pilot")
# IZUM cameras of shared/contracts/registry/cameras.json: observability only.
CAMERAS: dict[str, dict] = {c["camera_id"]: c for c in REGISTRY.get("cameras", [])}


def require_light(intersection_id: str) -> dict:
    """The registry entry, or ValueError for an id that no light has."""
    try:
        return LIGHTS[intersection_id]
    except KeyError:
        raise ValueError(f"unknown intersection id {intersection_id!r}") from None
