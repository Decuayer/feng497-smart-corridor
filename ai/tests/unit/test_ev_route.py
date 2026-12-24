from pathlib import Path
from types import SimpleNamespace

from corridor_ai.common.registry import Fixture
from corridor_ai.congestion import greenwave as GW

FX = Fixture("f", Path("n"), {}, {}, corridor_routes={"kpi": ("a", "b", "c")}, kpi_route="kpi")
NET = SimpleNamespace(
    getEdge=lambda e: e,
    getFastestPath=lambda a, b, vClass: ([SimpleNamespace(getID=lambda x=x: x) for x in (a, b)], 1),
)


def test_the_corridor_stays_the_default_route():
    assert GW.on_route(FX, NET, {"preempt": True}) is FX


def test_the_fastest_route_keeps_origin_and_destination():
    fx = GW.on_route(FX, NET, {"preempt": True, "route": "fastest"})
    assert fx.corridor_edges == ("a", "c")
    assert fx.corridor_routes["kpi"] == ("a", "b", "c")  # the study's own routes are untouched
