"""S6 measures: pure parts (no SUMO)."""

import xml.etree.ElementTree as ET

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
