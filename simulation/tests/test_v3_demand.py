"""Cordon rule and kerb stops of izmir_twin_v3 (no SUMO needed)."""

import re
from types import SimpleNamespace

from corridor_twin.demand import _boundary, cordon
from corridor_twin.scenarios import kerb_stops_xml


class Node:
    def __init__(self, nid):
        self.nid, self.inc, self.out = nid, [], []

    def getID(self):
        return self.nid

    def getIncoming(self):
        return self.inc

    def getOutgoing(self):
        return self.out


def edge(eid, a, b):
    e = SimpleNamespace(getID=lambda: eid, getFromNode=lambda: a, getToNode=lambda: b)
    a.out.append(e)
    b.inc.append(e)
    return e


def test_the_end_of_a_two_way_road_is_on_the_cordon():
    end, inner = Node("end"), Node("inner")
    edge("7", end, inner)
    edge("-7", inner, end)
    assert _boundary(end) and cordon(end)


def test_a_one_way_street_cut_inside_a_junction_is_not():
    mid, junction = Node("mid"), Node("junction")
    edge("9#0", junction, mid)
    edge("9#1", mid, junction)
    assert _boundary(mid)  # what v1 and v2 took for a map edge
    assert not cordon(mid)


def net():
    lanes = [
        SimpleNamespace(allows=lambda c, bus=bus: c == "bus" or not bus) for bus in (True, False)
    ]
    e = SimpleNamespace(getLanes=lambda: lanes, getLength=lambda: 200.0)
    return SimpleNamespace(getEdge=lambda _: e)


def test_kerb_stops_are_fixed_by_their_seed_and_avoid_the_bus_lane():
    spec = {"seed": 1, "every_s": 300, "duration_s": [40, 150], "edges": ["a", "b"]}
    xml = "\n".join(kerb_stops_xml(spec, net(), 7200))
    assert xml == "\n".join(kerb_stops_xml(spec, net(), 7200))
    assert 'stop lane="a_1"' in xml and 'lane="a_0"' not in xml
    assert 30 < xml.count("<stop") < 66  # about 48 expected
    assert all(40 <= int(d) <= 150 for d in re.findall(r'duration="(\d+)"', xml))
    assert all(70 <= float(p) <= 150 for p in re.findall(r'endPos="([\d.]+)"', xml))
