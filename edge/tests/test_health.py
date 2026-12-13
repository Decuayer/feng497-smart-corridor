import random

import pytest

from corridor_edge.health.machine import HealthMachine, HealthSettings, State

S = HealthSettings(
    backoff_jitter=0, circuit_failures=4, circuit_retry_s=300, backoff_cap_s=3, stable_s=30
)


class Clock:
    now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock():
    return Clock()


def machine(clock, settings=S, **kwargs):
    changes = []
    m = HealthMachine("cam", settings, on_change=changes.append, clock=clock, **kwargs)
    return m, changes


def test_normal_life(clock):
    m, changes = machine(clock)
    m.connecting()
    m.frame()
    m.frame("low_fps")
    m.frame()
    m.fail("closed_by_server")
    m.connecting()
    assert [c.new for c in changes] == [
        State.ONLINE, State.DEGRADED, State.ONLINE, State.OFFLINE, State.BACKOFF, State.STARTING,
    ]  # fmt: skip
    assert changes[1].reason == "low_fps"


def test_frozen_goes_through_backoff(clock):
    m, changes = machine(clock)
    m.frame()
    m.fail("frozen", frozen=True)
    assert [c.new for c in changes[-2:]] == [State.FROZEN, State.BACKOFF]
    assert m.reason == "frozen"


def test_backoff_doubles_up_to_the_cap_then_the_circuit_opens(clock):
    m, _ = machine(clock)
    assert [m.fail("x") for _ in range(6)] == [1, 2, 3, 300, 300, 300]


def test_jitter_only_shortens_and_varies(clock):
    settings = S.model_copy(update={"backoff_jitter": 0.5, "circuit_failures": 1000})
    m, _ = machine(clock, settings, rng=random.Random(1))
    delays = [m.fail("x") for _ in range(200)][2:]
    assert 1.5 <= min(delays) < max(delays) <= 3
    assert len(set(delays)) > 100


def test_one_good_picture_does_not_reset_the_backoff(clock):
    m, _ = machine(clock)
    m.fail("x")
    m.frame()
    assert m.fail("x") == 2
    m.frame()
    clock.now += 31
    m.frame()
    assert m.fail("x") == 1
    assert m.total_failures == 3


def test_availability_and_fps(clock):
    m, _ = machine(clock)
    clock.now += 10
    for _ in range(11):
        m.frame()
        clock.now += 1
    assert m.fps == pytest.approx(10 / 11)
    m.fail("x")
    clock.now += 19
    assert m.availability == pytest.approx(10 / 40)  # up until the last picture
    assert m.frame_age_s == 20
