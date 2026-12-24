"""Intersection registry (shared/contracts) and simulation fixtures (ai/configs)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from corridor_ai.common.paths import AI_DIR, CONFIG_DIR, CONTRACTS_DIR, resolve


@dataclass(frozen=True)
class Intersection:
    id: str
    display_name: str
    sumo_tls_id: str | None


@dataclass(frozen=True)
class Fixture:
    name: str
    net: Path
    demand: dict[str, Any]
    agents: dict[str, str]  # contract id -> TLS id (insertion order = corridor order)
    description: str = ""
    corridor_routes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    kpi_route: str | None = None
    placeholder: bool = True

    @property
    def corridor_edges(self) -> tuple[str, ...]:
        """Edges of the emergency-KPI corridor route (empty if none defined)."""
        return self.corridor_routes.get(self.kpi_route or "", ())

    @property
    def disclaimer(self) -> str:
        if not self.placeholder:
            if not self.name.startswith("izmir_twin_v1"):
                return (
                    f"Fixture: {self.name}. Digital twin {self.net.parent.name} (simulation/): "
                    "OSM network with documented fixes, 100 % of the observed counts, "
                    "estimated (Webster) signal plans, not field plans. Simulation only."
                )
            return (
                f"Fixture: {self.name}. Digital twin izmir_twin_v1 (simulation/): OSM network, "
                "IZUM-calibrated cordon demand at a network-capacity factor, estimated "
                "(Webster) signal plans, not field plans. Simulation only."
            )
        return (
            f"Fixture: {self.name}. Relative improvement on a placeholder fixture, "
            "not the real digital twin."
        )


@lru_cache(maxsize=1)
def load_intersections() -> tuple[Intersection, ...]:
    data = yaml.safe_load((CONTRACTS_DIR / "intersections.yaml").read_text(encoding="utf-8"))
    return tuple(
        Intersection(
            id=i["id"],
            display_name=i["display_name"],
            sumo_tls_id=None if i.get("sumo_tls_id") in (None, "TBD") else i["sumo_tls_id"],
        )
        for i in data["intersections"]
    )


def intersection_ids() -> list[str]:
    return [i.id for i in load_intersections()]


def area_intersection_ids() -> list[str]:
    """Lights of the further pilot areas (`areas`): known to the simulation, not to the messages."""
    data = yaml.safe_load((CONTRACTS_DIR / "intersections.yaml").read_text(encoding="utf-8"))
    return [i["id"] for a in data.get("areas") or [] for i in a["intersections"]]


# A camera-calibrated scenario built by `python -m corridor_twin camera` (ADR 0008) is a fixture
# of its own: the twin's network with that scenario's demand.
CAMERA_FIXTURE = re.compile(r"izmir_twin_v1_(camera_calibrated_[a-z0-9_]{1,48})")


def camera_fixture(base: dict, scenario: str) -> dict:
    path = f"../simulation/scenarios/izmir_twin_v1/{scenario}/{scenario}.rou.xml.gz"
    if not resolve(path, AI_DIR).exists():
        raise KeyError(f"no camera-calibrated scenario '{scenario}' (build it in simulation/)")
    return base | {
        "description": f"Digital twin, demand of the recorded camera session {scenario}.",
        "demand": {"type": "file", "path": path},
    }


TWIN_V2 = "izmir_twin_v2"


def active_twin() -> str:
    """The twin of the congestion study: `CORRIDOR_TWIN`, by default izmir_twin_v2."""
    return os.environ.get("CORRIDOR_TWIN") or TWIN_V2


def twin_fixture(base: dict, twin: str, scenario: str) -> dict:
    """`<twin>_<scenario>`: every scenario folder of a twin is a fixture. A twin is an entry of
    fixtures.yaml with `scenarios: true`."""
    folder = f"../simulation/scenarios/{twin}/{scenario}"
    meta = resolve(f"{folder}/scenario.yaml", AI_DIR)
    if not re.fullmatch(r"[a-z0-9_]{1,64}", scenario) or not meta.exists():
        raise KeyError(f"no scenario '{scenario}' in {twin}")
    info = yaml.safe_load(meta.read_text("utf-8"))
    files = [str(resolve(f"{folder}/{f}", AI_DIR)) for f in info["route_files"]]
    return base | {
        "description": info.get("description", info["label"]),
        "demand": {"type": "file", "path": f"{folder}/{info['route_files'][0]}",
                   "extra_files": files[1:], "scenario": scenario},
    }  # fmt: skip


def load_fixture(name: str, fixtures_file: Path | None = None) -> Fixture:
    data = yaml.safe_load((fixtures_file or CONFIG_DIR / "fixtures.yaml").read_text("utf-8"))
    if name not in data and (m := CAMERA_FIXTURE.fullmatch(name)):
        data[name] = camera_fixture(data["izmir_twin_v1"], m.group(1))
    if name not in data:
        for twin in [t for t, d in data.items() if d.get("scenarios")]:
            if name.startswith(twin + "_"):
                data[name] = twin_fixture(data[twin], twin, name.removeprefix(twin + "_"))
                break
    if name not in data:
        raise KeyError(f"unknown fixture '{name}'; available: {sorted(data)}")
    raw = data[name]
    agents = {str(k): str(v) for k, v in raw["agents"].items()}
    known = {*intersection_ids(), *area_intersection_ids()}
    bad = set(agents) - known
    if bad:
        raise ValueError(f"fixture '{name}' uses unknown intersection ids {sorted(bad)}")
    demand = dict(raw.get("demand", {"type": "file"}))
    for key in ("path", "background"):
        if key in demand:
            demand[key] = str(resolve(demand[key], AI_DIR))
    corridor = raw.get("corridor") or {}
    if "file" in corridor:
        data_c = yaml.safe_load(resolve(corridor["file"], AI_DIR).read_text("utf-8"))
        routes = {k: tuple(v["edges"]) for k, v in data_c["routes"].items()}
    else:
        routes = {k: tuple(v) for k, v in (corridor.get("routes") or {}).items()}
    kpi_route = corridor.get("kpi_route")
    if kpi_route is not None and kpi_route not in routes:
        raise ValueError(f"fixture '{name}': kpi_route '{kpi_route}' not in corridor routes")
    return Fixture(
        name=name,
        net=resolve(raw["net"], AI_DIR),
        demand=demand,
        agents=agents,
        description=str(raw.get("description", "")).strip(),
        corridor_routes=routes,
        kpi_route=kpi_route,
        placeholder=bool(raw.get("placeholder", True)),
    )


def lights_on_routes(net, routes) -> list[str]:
    """TLS ids passed by the given edge routes, in order of first passage."""
    out: list[str] = []
    for edges in routes:
        for a, b in zip(edges, edges[1:], strict=False):
            for c in net.getEdge(a).getOutgoing().get(net.getEdge(b), []):
                if c.getTLSID() and c.getTLSID() not in out:
                    out.append(c.getTLSID())
    return out


_CONTROLLED: dict[tuple, dict[str, str]] = {}


def controlled_lights(fixture: Fixture, mode: str = "six") -> dict[str, str]:
    """Agent name -> TLS id of the lights the controllers drive in `mode`.

    * ``six``: the fixture's named contract intersections (``fixture.agents``);
    * ``corridor``: those + every light on a corridor route (both directions);
    * ``network``: every traffic light of the network.

    The named intersections keep their contract id and come first (corridor
    order); other lights are named by their TLS id, in order of first passage
    along the corridor routes, then by id. Only the named intersections appear in
    contract messages (MQTT/V2I): the contracts enumerate those six ids."""
    if mode == "six":
        return dict(fixture.agents)
    if mode not in ("corridor", "network"):
        raise ValueError(f"unknown control mode '{mode}'")
    key = (str(fixture.net), mode, tuple(fixture.agents.items()),
           tuple(fixture.corridor_routes.items()))  # fmt: skip
    if key not in _CONTROLLED:
        import sumolib

        net = sumolib.net.readNet(str(fixture.net), withPrograms=True)
        out = dict(fixture.agents)
        taken = set(out.values())
        extra = [
            t for t in lights_on_routes(net, fixture.corridor_routes.values()) if t not in taken
        ]
        if mode == "network":
            rest = sorted(t.getID() for t in net.getTrafficLights())
            extra += [t for t in rest if t not in taken and t not in extra]
        out.update({t: t for t in extra})
        _CONTROLLED[key] = out
    return dict(_CONTROLLED[key])
