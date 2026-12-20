"""S6 measures: pure parts (no SUMO)."""

import xml.etree.ElementTree as ET

import pytest
from corridor_twin import measures as M


def test_bus_bays_move_only_the_stops_off_the_lane():
    xml = '<route id="r"/><stop lane="a_0" endPos="5" duration="20"/><stop lane="b_0" endPos="9"/>'
    assert M.bus_bays(xml).count('parking="true"') == 2
    one = M.bus_bays(xml, {'lane="a_0"'})
    assert one.count('parking="true"') == 1 and one.index("parking") < one.index("a_0")
    assert M.bus_bays(M.bus_bays(xml)) == M.bus_bays(xml)


def test_new_signals_get_safe_transitions_and_greens_within_limits():
    tl = ET.fromstring('<tlLogic id="x"><phase duration="42" state="GGr"/><phase duration="3" '
                       'state="yyr"/><phase duration="42" state="rrG"/></tlLogic>')  # fmt: skip
    M.signal_program(tl, 60)
    got = [(int(p.get("duration")), p.get("state")) for p in tl.iter("phase")]
    assert got == [(26, "GGr"), (3, "yyr"), (1, "rrr"), (26, "rrG"), (3, "rry"), (1, "rrr")]


def test_turn_bans_name_the_movement():
    assert '<delete from="a" to="b"/>' in M.turn_xml([{"from": "a", "to": "b"}])


class _Net:
    """a -> b -> z is banned at a -> b; c is the detour from a, x only leads to a."""

    def getEdge(self, e):
        return type("E", (), {"getID": lambda self: e, "getLength": lambda self: 100.0})()

    def getFastestPath(self, a, z, vClass):
        ways = {"a": ["a", "c", "z"]}
        ids = ways.get(a.getID())
        return ([self.getEdge(i) for i in ids] if ids else None), 0.0


def test_banned_turns_send_only_the_vehicles_that_used_them_around():
    xml = '<route edges="x a b z"/><route edges="x a z"/>'
    out, n = M.reroute(xml, _Net(), {("a", "b")})
    assert n == 1
    assert out == '<route edges="x a c z"/><route edges="x a z"/>'


@pytest.mark.parametrize("attrs", ['lane="s_0" endPos="9"', 'parking="true" lane="s_0"'])
def test_a_bus_goes_around_the_ban_but_still_calls_at_its_stop(attrs):
    class Net(_Net):
        def getFastestPath(self, a, b, vClass):  # noqa: N802, N803, ARG002 - sumolib's name
            legs = {("a", "s"): ["a", "c", "s"], ("s", "z"): ["s", "z"], ("a", "z"): ["a", "z"]}
            ids = legs.get((a.getID(), b.getID()))
            return (tuple(map(self.getEdge, ids)), 1.0) if ids else (None, 1e9)

    stop = f"<stop {attrs}/>"
    xml = f'<route id="bus" edges="x a b s z">{stop}</route>'
    out, n = M.reroute(xml, Net(), {("a", "b")})
    assert n == 1 and out == f'<route id="bus" edges="x a c s z">{stop}</route>'


def test_a_stop_off_its_route_fails_in_the_build_not_in_the_run():
    M.check_stops(
        '<route edges="a b c"><stop lane="a_0"/><stop parking="true" lane="c_1"/></route>'
    )
    for stops in ('<stop lane="z_0"/>', '<stop lane="c_0"/><stop lane="a_0"/>'):
        with pytest.raises(RuntimeError, match="is not on the route"):
            M.check_stops(f'<route edges="a b c">{stops}</route>')


def test_a_parked_vehicle_blocks_the_middle_of_the_kerb_lane_for_the_whole_run():
    xml = '<routes>\n    <vType id="car"/>\n    <route id="r" edges="a"/>\n</routes>'
    root = ET.fromstring(M.routes_for({"parked": ["a"]}, xml, _Net()))
    assert [c.tag for c in root] == ["vType", "vType", "vehicle", "route"]
    stop = root.find("vehicle/stop")
    assert stop.get("lane") == "a_0" and float(stop.get("endPos")) == 50.0
    assert float(stop.get("duration")) >= 2 * 3600 and stop.get("parking") is None
