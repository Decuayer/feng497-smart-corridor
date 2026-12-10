#!/usr/bin/env python3
"""Export phase plans and the camera-lane map of osm_alsancak_v1 to shared/contracts/registry/.

    python ai/scripts/export_contract_registry.py [--check]

Reads the network with sumolib (no simulation) and the light ids from
shared/contracts/intersections.yaml. ``--check`` compares with the committed files instead of
writing them.

* ``phase_plans.json``: per light, ``P1``, ``P2``, ... in the order of the network's green
  phases. ``sumo_index`` is the index the AI's PhaseMachine uses.
* ``lane_map.json``: camera lane id ``{approach}_{n}`` (n = 1 at the kerb) -> SUMO lane id.

DRAFT: the controller side of the phase plans (relay channels) is Tolga's, the camera lanes are
Nihat's, the network is Öykü's.
"""

from __future__ import annotations

import argparse
import json
import math
import sys

import sumolib
import yaml

from corridor_ai.common.config import SignalLimits
from corridor_ai.common.paths import AI_DIR, CONTRACTS_DIR
from corridor_ai.sim.tls_model import load_tls_models

NET = AI_DIR / "sim_fixtures" / "osm_alsancak_v1" / "osm.net.xml.gz"
OUT = CONTRACTS_DIR / "registry"
SIDES = ["north", "north_east", "east", "south_east", "south", "south_west", "west", "north_west"]
BEARING_M = 30.0  # the arm's direction is taken from its last 30 m before the stop line


def lights() -> dict[str, str]:
    """Registry id -> TLS id in this fixture."""
    reg = yaml.safe_load((CONTRACTS_DIR / "intersections.yaml").read_text("utf-8"))
    entries = reg["intersections"] + reg["network_lights"]
    return {e["id"]: e["prototype_fixture_v1"]["tls_id"] for e in entries}


def arm_bearing(edge) -> float:
    """Compass bearing (degrees) of the side the edge comes from."""
    shape = edge.getShape()
    x1, y1 = shape[-1]
    dist = 0.0
    x0, y0 = shape[0]
    for (ax, ay), (bx, by) in zip(reversed(shape[1:]), reversed(shape[:-1]), strict=True):
        dist += math.hypot(ax - bx, ay - by)
        if dist >= BEARING_M:
            x0, y0 = bx, by
            break
    return math.degrees(math.atan2(x0 - x1, y0 - y1)) % 360


def approaches(edges) -> dict[str, str]:
    """Edge id -> approach name; a second arm on the same side gets the suffix _2."""
    out, used = {}, {}
    for bearing, eid in sorted((arm_bearing(e), e.getID()) for e in edges):
        side = SIDES[round(bearing / 45) % 8]
        used[side] = used.get(side, 0) + 1
        out[eid] = side if used[side] == 1 else f"{side}_{used[side]}"
    return out


def build() -> dict[str, dict]:
    net = sumolib.net.readNet(str(NET), withPrograms=True)
    models = load_tls_models(NET)
    limits = SignalLimits()
    head = {
        "status": "DRAFT",
        "version": "0.2.0",
        "generated_by": "ai/scripts/export_contract_registry.py",
        "fixture": "ai/sim_fixtures/osm_alsancak_v1",
    }
    plans, lanes = {}, {}
    for cid, tid in lights().items():
        model = models[tid]
        edges = {net.getLane(ln).getEdge() for ln in model.incoming_lanes}
        names = approaches(edges)
        lanes[cid] = {}
        for edge in sorted(edges, key=lambda e: names[e.getID()]):
            own = [ln for ln in edge.getLanes() if ln.getID() in model.incoming_lanes]
            for n, lane in enumerate(own, 1):  # SUMO index 0 is the kerb lane
                lanes[cid][f"{names[edge.getID()]}_{n}"] = {
                    "approach": names[edge.getID()],
                    "sumo_lane_id": lane.getID(),
                }
        by_sumo = {v["sumo_lane_id"]: k for k, v in lanes[cid].items()}
        plans[cid] = {
            "phases": [
                {
                    "phase_id": f"P{i + 1}",
                    "sumo_index": i,
                    "default_green_s": min(max(g, limits.min_green_s), limits.max_green_s),
                    "lanes": sorted(by_sumo[ln] for ln in served),
                }
                for i, (g, served) in enumerate(
                    zip(model.planned_green_s, model.lanes_by_phase, strict=True)
                )
            ]
        }
    return {
        "phase_plans.json": {**head, "plans": plans},
        "lane_map.json": {**head, "intersections": lanes},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    stale = []
    for name, data in build().items():
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        path = OUT / name
        if args.check:
            if not path.exists() or path.read_text("utf-8") != text:
                stale.append(name)
        else:
            OUT.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print("wrote", path)
    if stale:
        print(f"out of date: {stale}; run ai/scripts/export_contract_registry.py", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
