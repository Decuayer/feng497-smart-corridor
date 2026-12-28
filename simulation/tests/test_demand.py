"""Demand helpers with a tiny fake network (no SUMO)."""

import pytest
from corridor_twin import demand as D


class Lane:
    def __init__(self, cls="passenger"):
        self.cls = cls

    def allows(self, v):
        return True


class Node:
    def __init__(self, nid):
        self.nid, self.inc, self.out = nid, [], []

    def getID(self):
        return self.nid

    def getIncoming(self):
        return self.inc

    def getOutgoing(self):
        return self.out


class Edge:
    def __init__(self, eid, typ, frm, to, lanes=1):
        self.eid, self.typ, self.frm, self.to = eid, typ, frm, to
        self.lanes = [Lane() for _ in range(lanes)]
        frm.out.append(self)
        to.inc.append(self)

    def getID(self):
        return self.eid

    def getType(self):
        return self.typ

    def getFromNode(self):
        return self.frm

    def getToNode(self):
        return self.to

    def getLanes(self):
        return self.lanes

    def getLaneNumber(self):
        return len(self.lanes)

    def allows(self, v):
        return True


class Net:
    """o --in(res)--> A --art1(primary)--> B --art2(primary)--> C --out(res)--> o
    A <--side(res)-- D <--x(res)-- E (inner grid)"""

    def __init__(self):
        n = {k: Node(k) for k in ["src", "A", "B", "C", "dst", "D", "E"]}
        self.e = {
            "in": Edge("in", "highway.residential", n["src"], n["A"]),
            "art1": Edge("art1", "highway.primary", n["A"], n["B"], 2),
            "art2": Edge("art2", "highway.primary_link", n["B"], n["C"]),
            "out": Edge("out", "highway.residential", n["C"], n["dst"]),
            "side": Edge("side", "highway.residential", n["D"], n["A"]),
            "x": Edge("x", "highway.residential", n["E"], n["D"]),
            "y": Edge("y", "highway.residential", n["D"], n["E"]),
        }

    def getEdge(self, eid):
        return self.e[eid]

    def getEdges(self):
        return list(self.e.values())


LOCAL = {"residential", "unclassified"}


def test_routes_keep_local_streets_only_at_the_boundary():
    net = Net()
    routes = [
        ["in", "art1", "art2", "out"],  # boundary access and egress: kept
        ["art1", "art2"],  # starts inside the network (node A is no boundary): dropped
        ["side", "art1"],  # starts inside the street grid: dropped
        ["art1", "art2", "out", "x"],  # not possible in reality, but local in the middle
    ]
    kept = D.no_rat_runs(routes, net, LOCAL)
    assert kept == [routes[0]]


def test_entry_rates_by_class_and_lanes():
    net = Net()
    rates = {"primary": 900, "residential": 10, "default": 5}
    out = D.entry_rates([net.e["in"], net.e["art1"], net.e["art2"]], rates)
    assert out == {"in": 10, "art1": 1800, "art2": 900}  # *_link counts as its road class


def test_load_factor_of_the_observed_points():
    net = Net()
    rates = {"primary": 900, "default": 10}
    assert D.fit_rho(net, {"art1": 900}, rates, cap=1.0) == pytest.approx(0.5)
    assert D.fit_rho(net, {"art1": 3600}, rates, cap=1.0) == 1.0  # capped


def test_counts_file(tmp_path):
    p = tmp_path / "c.xml"
    D.write_counts(p, {"a": 3600}, 1800, 900, "t")
    text = p.read_text()
    assert text.count("<interval") == 2 and 'entered="900.00"' in text


def test_bus_flow_xml():
    lines = D.bus_xml({"g": {"in": 12, "out": 0}}, {"g": {"in": ["a", "b"], "out": []}}, 4500)
    assert any('period="exp(0.003333)"' in x for x in lines)
    assert not any("bus_g_out" in x for x in lines)


def test_route_elements_are_sorted_by_departure():
    """SUMO reads route files incrementally: a late-listed element with an earlier begin is
    reached too late (a vehicle is dropped, a flow starts late)."""
    import re

    from corridor_twin.scenarios import sort_by_depart

    xml = (
        '<?xml version="1.0"?>\n<!-- h -->\n<routes>\n'
        '    <vType id="car"/>\n'
        '    <flow id="b" begin="900.00" end="1800" period="exp(0.1)"><route edges="x"/></flow>\n'
        '    <flow id="a" begin="0.00" end="900" period="exp(0.1)">\n'
        '        <route edges="x y"/>\n    </flow>\n'
        '    <route id="r" edges="x"/>\n'
        '    <flow id="bus" route="r" begin="0" end="4500" period="exp(0.001)"/>\n'
        '    <vehicle id="inc" depart="300"><route edges="x"/><stop lane="x_0" duration="9"/>'
        "</vehicle>\n</routes>\n"
    )
    out = sort_by_depart(xml)
    ids = re.findall(r'<(?:flow|vehicle) id="(\w+)"', out)
    assert ids == ["a", "bus", "inc", "b"]  # stable for equal begins
    assert out.index('<route id="r"') < out.index('id="bus"')
    assert out.count("<route") == xml.count("<route") and out.startswith("<?xml")
