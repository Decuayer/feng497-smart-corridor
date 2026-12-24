import numpy as np
from corridor_twin import od as O


class Phase:
    def __init__(self, state, duration):
        self.state, self.duration = state, duration


class Lane:
    def __init__(self, lid):
        self.lid = lid

    def getID(self):  # noqa: N802
        return self.lid

    def allows(self, _):
        return True


class Edge:
    def __init__(self, lid):
        self.lanes = [Lane(lid)]

    def getLanes(self):  # noqa: N802
        return self.lanes


class Light:
    def getID(self):  # noqa: N802
        return "t"

    def getPrograms(self):  # noqa: N802
        phases = [Phase("Gr", 60), Phase("yr", 4), Phase("rG", 10), Phase("ry", 4)]
        return {"0": type("P", (), {"getPhases": lambda _: phases})()}

    def getConnections(self):  # noqa: N802
        return [(Lane("a_0"), None, 0), (Lane("b_0"), None, 1)]


class Net:
    def getTrafficLights(self):  # noqa: N802
        return [Light()]

    def getEdge(self, e):  # noqa: N802
        return Edge(f"{e}_0")


def test_every_phase_gets_a_share_within_the_limits():
    const, coef, low, high, groups = O.green_variables(Net(), ["a", "b"], [], 1800.0)
    assert coef.toarray().tolist() == [[1800.0, 0.0], [0.0, 1800.0]]
    assert np.all(const == 0)
    assert np.allclose(low, 10 / 120) and np.allclose(high, 60 / 78)
    assert groups == [([0, 1], 1 - 8 / 120)]
