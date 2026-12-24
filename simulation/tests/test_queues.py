"""Queue length along an approach road (no SUMO needed)."""

from types import SimpleNamespace

from corridor_twin.queues import approach_queues, queue_m


def test_queue_is_the_length_of_slow_streets_and_its_standing_part():
    q = queue_m([50, 8, 30, 5, 9], [1000, 200, 300, 100, 50])
    assert q == {"queued_m": 350, "standing_m": 150}
    assert queue_m([5, 30], [100, 100])["standing_m"] == 0


def test_an_empty_street_is_not_a_queue():
    net = SimpleNamespace(getEdge=lambda _: SimpleNamespace(getSpeed=lambda: 13.9, getLength=lambda: 400.0))  # fmt: skip # noqa: E501
    ivs = [(0, {"a": {"sampledSeconds": 0.0, "speed": 0.0}}),
           (300, {"a": {"sampledSeconds": 900.0, "speed": 1.0}})]  # fmt: skip
    r = approach_queues(ivs, net, {"x": ["a"]})["x"]
    assert r == {"length_m": 400, "mean_m": 200, "max_m": 400, "max_standing_m": 400}
