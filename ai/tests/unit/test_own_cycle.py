from corridor_ai.common.config import SignalLimits
from corridor_ai.congestion.strategies import own_cycle_plan, worst_load
from corridor_ai.control.coordinated import splits_for_cycle

L = SignalLimits()


def test_empty_side_street_gets_the_minimum_only():
    y = [0.0, 0.6]
    common = splits_for_cycle(y, 100, L)
    own = own_cycle_plan(y, L).greens_s
    assert common == (32, 60)  # the cap of 60 s leaves 22 s of unused green
    assert own[0] == L.min_green_s and own[1] >= 58
    assert worst_load(y, own, L) < worst_load(y, common, L)


def test_own_cycle_respects_the_limits():
    for y in ([0.03, 0.31, 0.64], [0.5, 0.5], [0.0, 0.0], [0.2, 0.2, 0.2, 0.2]):
        g = own_cycle_plan(y, L).greens_s
        assert all(L.min_green_s <= x <= L.max_green_s for x in g)
