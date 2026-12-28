"""GEH, MAPE, gridlock criterion (pure)."""

import math

import pytest
from corridor_twin.calibrate import gridlock_free
from corridor_twin.validate import geh, geh_share, mape


def test_geh_known_values():
    assert geh(100, 100) == 0
    assert geh(0, 0) == 0
    assert geh(1100, 1000) == pytest.approx(math.sqrt(2 * 100**2 / 2100))
    assert geh(3463, 3100) < 7


def test_geh_share_and_mape():
    assert geh_share([1, 4.9, 5.0, 7]) == 0.5
    assert geh_share([]) == 0
    assert mape([(110, 100), (90, 100)]) == pytest.approx(10)


def test_gridlock_criterion():
    ok = {"teleports": 10, "inserted": 2000, "backlog": 20, "loaded": 2020}
    assert gridlock_free(ok)
    assert not gridlock_free({**ok, "teleports": 30})
    assert not gridlock_free({**ok, "backlog": 100})
