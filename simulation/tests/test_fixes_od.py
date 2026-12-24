"""izmir_twin_v2 building blocks without SUMO: phase merging, the O/D programme, vTypes, sweep."""

import xml.etree.ElementTree as ET

import pytest
from corridor_twin import build_lp as B
from corridor_twin import fixes as F
from corridor_twin import od as O
from corridor_twin import sweep as W


class Node:
    def __init__(self, nid, kind="priority"):
        self.nid, self.kind, self.inc, self.out = nid, kind, [], []

    def getID(self):
        return self.nid

    def getType(self):
        return self.kind

    def getIncoming(self):
        return self.inc

    def getOutgoing(self):
        return self.out


class Lane:
    def __init__(self, edge, i):
        self.edge, self.i = edge, i

    def getID(self):
        return f"{self.edge.eid}_{self.i}"

    def getIndex(self):
        return self.i

    def allows(self, _):
        return True


class Conn:
    def __init__(self, lane):
        self.lane = lane

    def getFromLane(self):
        return self.lane

    def getTLSID(self):
        return ""

    def getState(self):
        return "M"


class Edge:
    def __init__(self, eid, a, b, lanes=1, kind="highway.primary", length=100):
        self.eid, self.a, self.b, self.kind, self.length = eid, a, b, kind, length
        self.lanes = [Lane(self, i) for i in range(lanes)]
        a.out.append(self)
        b.inc.append(self)

    def getID(self):
        return self.eid

    def getType(self):
        return self.kind

    def getLaneNumber(self):
        return len(self.lanes)

    def getLanes(self):
        return self.lanes

    def getFromNode(self):
        return self.a

    def getToNode(self):
        return self.b

    def getLength(self):
        return self.length

    def getSpeed(self):
        return 13.9

    def allows(self, _):
        return True

    def getOutgoing(self):
        return {o: [Conn(ln) for ln in self.lanes[: o.getLaneNumber()]] for o in self.b.out}


class Net:
    def __init__(self, edges):
        self.e = {e.eid: e for e in edges}

    def getEdge(self, i):
        return self.e[i]

    def getEdges(self):
        return list(self.e.values())

    def getTrafficLights(self):
        return []


@pytest.fixture
def merge_net():
    """Two entries (2 lanes each) merge into a 2-lane road that is counted."""
    a, b, m, x = Node("a"), Node("b"), Node("m"), Node("x")
    y = Node("y")
    return Net([Edge("in1", a, m, 2), Edge("in2", b, m, 2), Edge("main", m, x, 2),
                Edge("out", x, y, 2)])  # fmt: skip


def test_zipper_needs_an_arterial_merge_with_a_lane_loss(merge_net):
    m = merge_net.getEdge("main").getFromNode()
    assert F.is_zipper_merge(m)
    merge_net.getEdge("in2").kind = "highway.residential"
    assert not F.is_zipper_merge(m)


def test_zipper_accepts_a_one_way_merge_with_a_diverge_but_no_crossing():
    class Conn:
        def __init__(self, i, direction="s"):
            self.i, self.direction = i, direction

        def getDirection(self):
            return self.direction

        def getFromLane(self):
            return self

        def getIndex(self):
            return self.i

    a, r, m, x, y = (Node(i) for i in "armxy")
    main, ramp = Edge("main", a, m, 3), Edge("ramp", r, m, 1)
    out, leave = Edge("out", m, x, 3), Edge("leave", m, y, 2)
    turn = ["r"]
    main.getOutgoing = lambda: {out: [Conn(0), Conn(1), Conn(2)], leave: [Conn(0, turn[0])]}
    ramp.getOutgoing = lambda: {out: [Conn(0)]}
    assert F.is_zipper_merge(m)
    ramp.getOutgoing = lambda: {out: [Conn(0)], leave: [Conn(0)]}  # paths would cross
    assert not F.is_zipper_merge(m)
    ramp.getOutgoing = lambda: {out: [Conn(0)]}
    leave.b = r  # two-way side road: right in, right out
    assert F.is_zipper_merge(m)
    turn[0] = "l"  # a left turn crosses the joining road
    assert not F.is_zipper_merge(m)


def test_merge_states_only_joins_phases_without_new_foe_pairs():
    foes = {(0, 1), (1, 2)}
    ok = lambda s: all(not (s[i] == "G" and s[j] == "G") for i, j in foes)  # noqa: E731
    assert F.merge_states(["Grr", "rGr", "rrG"], foes, ok) == ["GrG", "rGr"]
    assert F.merge_states(["Gr", "rG"], {(0, 1)}, ok) == ["Gr", "rG"]  # two phases stay


def test_local_phase_becomes_a_yielding_green_only_where_it_is_valid():
    states = ["GGrr", "rrGr", "rrrG"]
    assert F.fold_local_phases(states, {3}, lambda s: s != "GGrg") == ["GGrr", "rrGg"]
    assert F.fold_local_phases(states, {3}, lambda s: False) == states
    assert F.fold_local_phases(states, set(), lambda s: True) == states  # arterial link: keep


def test_od_respects_capacity_and_prefers_the_count(merge_net):
    routes = [("in1", "main", "out"), ("in2", "main", "out")]
    od = O.solve(merge_net, routes, {"in1": 3000, "in2": 3000}, {"main": 3000},
                 max_route_share=1.0)  # fmt: skip
    assert od.counts["main"] == pytest.approx(3000)
    tight = O.solve(merge_net, routes, {"in1": 3000, "in2": 3000}, {"main": 9000},
                    max_route_share=1.0)  # fmt: skip
    assert tight.counts["main"] == pytest.approx(0.95 * 2 * 1800)


def test_a_low_count_reduces_demand(merge_net):
    """The v1 twin carried 980 veh/h where the camera counted 344: a count must be a ceiling."""
    routes = [("in1", "main", "out"), ("in2", "main", "out")]
    od = O.solve(merge_net, routes, {"in1": 900, "in2": 900}, {"main": 344}, max_route_share=1.0)
    assert od.counts["main"] == pytest.approx(344)
    assert od.total == pytest.approx(344)


def test_od_rejects_a_count_no_route_can_reach(merge_net):
    with pytest.raises(ValueError, match="no candidate route"):
        O.solve(merge_net, [("in1", "main")], {"in1": 100}, {"out": 50})


def test_flow_xml_scales_with_shape_and_factor():
    od = O.ODResult([("a", "b")], [360.0], {}, {}, {})
    rates = [float(ET.fromstring(x).get("period")[4:-1]) * 3600
             for x in O.flow_xml(od, [0.5, 1.0], 900, factor=1.1)]  # fmt: skip
    assert rates == pytest.approx([198, 396], rel=1e-4)


def test_vtypes_split_the_mix_into_informed_and_fixed_drivers():
    root = ET.fromstring("<r>" + B.vtypes_xml({"common": {"tau": 1.1}, "reroute_share": 0.25})
                         + "</r>")  # fmt: skip
    dist = root.find("vTypeDistribution")
    p = dict(zip(dist.get("vTypes").split(), map(float, dist.get("probabilities").split()),
                 strict=True))  # fmt: skip
    assert sum(p.values()) == pytest.approx(1, abs=1e-3)
    assert sum(v for k, v in p.items() if k.endswith("_informed")) == pytest.approx(0.25, abs=1e-3)
    types = {v.get("id"): v for v in root.iter("vType")}
    assert all(v.get("tau") == "1.1" for v in types.values())
    assert types["bus"].find("param").get("value") == "false"  # buses keep their line


def test_sweep_ranges_keep_tau_at_or_above_the_step_length():
    pts = W.latin_hypercube(20, 1)
    assert pts == W.latin_hypercube(20, 1)
    for k, (lo, hi) in W.RANGES.items():
        assert all(lo <= p[k] <= hi for p in pts)
    assert W.RANGES["tau"][0] >= 1.0


def test_score_is_zero_when_every_target_is_met():
    m = {"geh_mean": 0, "segment_kmh": 27.9, "network_kmh": 20, "teleport_share": 0.005}
    assert W.score({"off_peak": m}) == 0
    assert W.score({"off_peak": {**m, "teleport_share": 0.03}}) == pytest.approx(2)


def test_the_camera_scenario_never_runs_on_a_held_out_seed(tmp_path):
    from corridor_twin.camera_lp import build_camera_lp

    with pytest.raises(ValueError, match="held out"):
        build_camera_lp(None, tmp_path, [3000, 1001])


def test_an_observed_count_may_exceed_the_assumed_entry_load(merge_net):
    routes = [("in1", "main", "out"), ("in2", "main", "out")]
    load, counts = {"in1": 500, "in2": 500}, {"main": 1500}
    capped = O.solve(merge_net, routes, load, counts, max_route_share=1.0)
    assert capped.counts["main"] == pytest.approx(1000)
    free = O.solve(merge_net, routes, load, counts, max_route_share=1.0,
                   physical={"in1": 1800, "in2": 1800})  # fmt: skip
    assert free.counts["main"] == pytest.approx(1500)
    low = O.solve(merge_net, routes, load, {"main": 800}, max_route_share=1.0,
                  physical={"in1": 1800, "in2": 1800})  # fmt: skip
    assert low.total == pytest.approx(800)  # nothing extra without a count that asks for it


def test_a_volume_delay_curve_spreads_the_flow_before_the_limit(merge_net):
    """in1 -> main is the only way; in2 joins it. Above 60 % of `main` more vehicles cost time."""
    routes = [("in1", "main", "out"), ("in2", "main", "out")]
    args = (merge_net, routes, {"in1": 1500, "in2": 1500}, {"main": 2400})
    plain = O.solve(*args, max_route_share=1.0)
    curved = O.solve(*args, max_route_share=1.0, delay_steps=[[0.6, 30], [0.85, 300]])
    assert plain.counts["main"] == pytest.approx(2400) == curved.counts["main"]  # counts still win


def test_without_counts_destinations_follow_the_exit_capacity():
    """Pilot area B: without this limit every entry used its nearest exits and no pilot light."""
    routes = [("a", "x"), ("a", "m", "y"), ("b", "y")]
    lim = O.pair_limits(routes, {"a": 900, "b": 100}, {"x": 500, "y": 1000}, 1.5)
    assert lim == {
        ("a", "x"): pytest.approx(450),
        ("a", "y"): pytest.approx(900),
        ("b", "y"): pytest.approx(150),
    }


def test_the_exit_limit_moves_flow_to_the_other_exit(merge_net):
    routes = [("in1", "main"), ("in1", "main", "out")]
    load = {"in1": 900}
    free = O.solve(merge_net, routes, load, {}, max_route_share=1.0)
    even = O.solve(merge_net, routes, load, {}, max_route_share=1.0,
                   exits={"main": 900, "out": 900}, exit_slack=1.0)  # fmt: skip
    assert free.routes == [("in1", "main")]  # the shortest route takes everything
    assert even.flows == pytest.approx([450, 450])
