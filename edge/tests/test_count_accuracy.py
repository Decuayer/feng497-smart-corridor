"""Matching of automatic crossings with the hand count (no pictures needed)."""

import importlib.util

import pytest

from corridor_edge import paths

spec = importlib.util.spec_from_file_location(
    "count_accuracy", paths.EDGE / "scripts" / "count_accuracy.py"
)
ca = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ca)


def _h(t_in, t_out, cls="car", line="a"):
    return {"line_id": line, "t_in": t_in, "t_out": t_out, "cls": cls}


def _a(t, cls="car", direction="inbound", line="a"):
    return {"line_id": line, "t": t, "cls": cls, "direction": direction}


def test_a_waiting_vehicle_does_not_take_the_crossing_of_one_that_passes():
    # the first car waits on the line for 50 s, a second one passes meanwhile
    m = ca.match([(10, 60), (30, 31)], [30.5, 58.0], 1.0)
    assert m == {1: 0, 0: 1}
    assert len(ca.match([(10, 60), (30, 31)], [30.5], 1.0)) == 1  # one crossing, one vehicle


def test_precision_recall_and_direction():
    r = ca.score(
        [_h(10, 11), _h(20, 21, "motorcycle"), _h(30, 31)],
        [_a(10.5), _a(30.2, "bus"), _a(50), _a(12, direction="outbound"), _a(10.5, line="b")],
        0, 60, 1.0,
    )  # fmt: skip
    assert (r["hand"], r["automatic"], r["matched"], r["same_class"]) == (3, 3, 2, 1)
    assert r["precision"] == pytest.approx(2 / 3) and r["recall"] == pytest.approx(2 / 3)
    assert r["missed_by_class"] == {"motorcycle": 1} and r["wrong_direction_crossings"] == 1


def test_the_window_edge_does_not_create_false_counts():
    r = ca.score([_h(59.5, 60.4)], [_a(60.3), _a(60.9)], 0, 60, 1.0)
    assert (r["automatic"], r["matched"]) == (1, 1)


def test_wilson_interval():
    lo, hi = ca.wilson(9, 10)
    assert lo == pytest.approx(0.596, abs=0.002) and hi == pytest.approx(0.982, abs=0.002)
    assert ca.wilson(0, 0) is None
