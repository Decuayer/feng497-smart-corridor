"""Fake ESP32: safety limits, remote and local operation, watchdog and interlock."""

import random
import uuid

import pytest
from testbench.contracts import build, pilots
from testbench.controller import Board

LIGHTS = pilots()
DT = 0.05


class Bench:
    """A board with a simulated clock. Records every stage with its duration."""

    def __init__(self, iid="lozan"):
        self.t = 0.0
        self.board = Board(LIGHTS[iid], 0.0, 0.0)
        self.fw, self.seq, self.session = self.board.firmware, 0, str(uuid.uuid4())
        self.stages = []  # [stage, phase, seconds]

    def run(self, seconds):
        for _ in range(round(seconds / DT)):
            self.t += DT
            self.board.step(self.t, self.t)
            # The next phase may still be replaced during a change, so it is not part of the key.
            key = [self.fw.stage, self.fw.phase if self.fw.stage == "green" else None]
            if self.stages and self.stages[-1][:2] == key:
                self.stages[-1][2] += DT
            else:
                self.stages.append([*key, DT])
            green = [ln for ln, lamp in self.board.lamps().items() if lamp == "green"]
            assert not any(self.board.light.conflict(a, b) for a in green for b in green)
        return self

    def send(self, phase, green=20, **over):
        self.seq += 1
        cmd = {
            "command_id": str(uuid.uuid4()),
            "intersection_id": self.board.light.id,
            "session_id": self.session,
            "sequence": self.seq,
            "issuer": "webster",
            "mode": "adaptive",
            "target_phase": {"phase_id": phase, "green_duration_s": green},
            "transition": {"yellow_s": 3, "all_red_s": 1},
            "valid_for_ms": 15_000,
            **over,
        }
        self.fw.command(cmd, self.t)
        return self.fw.last_command

    def until(self, stage, phase=None, limit=120):
        for _ in range(round(limit / DT)):
            if self.fw.stage == stage and phase in (None, self.fw.phase):
                return self
            self.run(DT)
        raise AssertionError(f"never reached {stage} {phase}")


def check_timing(stages):
    """Every complete stage keeps the limits (one step of tolerance)."""
    for stage, _phase, seconds in stages[1:-1]:
        if stage == "green":
            assert 10 - DT <= seconds <= 60 + 2 * DT
        elif stage == "yellow":
            assert seconds == pytest.approx(3, abs=2 * DT)
        elif stage == "all_red":
            assert seconds == pytest.approx(1, abs=2 * DT)


@pytest.mark.parametrize("iid", LIGHTS)
def test_local_plan_serves_every_phase(iid):
    b = Bench(iid).run(300)
    assert {p for s, p, _ in b.stages if s == "green"} == set(LIGHTS[iid].phases)
    assert b.fw.mode == "local_webster"
    check_timing(b.stages)


@pytest.mark.parametrize("seed", range(8))
def test_random_commands_never_break_the_limits(seed):
    rng = random.Random(seed)
    b = Bench(rng.choice(list(LIGHTS)))
    for _ in range(150):
        b.run(rng.choice([0.2, 1, 4, 9, 15]))
        b.send(rng.choice(list(b.board.light.phases)), rng.choice([10, 25, 60]))
        if rng.random() < 0.05:
            b.fw.link_lost()
    check_timing(b.stages)
    assert not b.fw.interlock_tripped


def test_a_command_waits_for_the_minimum_green_and_is_then_applied():
    b = Bench("cankaya").until("green").run(2)
    assert b.send("P3")["result"] == "accepted"
    b.run(7)
    assert (b.fw.stage, b.fw.phase) == ("green", "P1")
    b.until("green", "P3")
    assert b.fw.mode == "remote" and b.fw.last_command["result"] == "applied"


def test_extensions_stop_at_the_maximum_green():
    b = Bench().until("green").run(1)
    while b.fw.stage == "green":
        assert b.send("P1", 10)["result"] == "applied"
        b.run(6)
    b.run(20)
    check_timing(b.stages)
    assert max(s for stage, _, s in b.stages if stage == "green") >= 59


def test_without_new_commands_the_local_plan_takes_over():
    b = Bench().until("green").run(1)
    b.send("P1", 10)
    b.run(1)
    assert b.fw.mode == "remote"
    b.run(40)
    assert b.fw.mode == "local_webster"


def test_a_command_that_comes_a_little_late_keeps_remote_mode():
    b = Bench().until("green").run(1)
    b.send("P1", 10)
    b.run(12)  # the requested green ended 2 s ago
    b.send("P2", 10)
    modes = set()
    for _ in range(100):
        b.run(DT)
        modes.add(b.fw.mode)
    assert modes == {"remote"}


def test_link_loss_means_local_plan():
    b = Bench().until("green").run(1)
    b.send("P1", 60)
    b.fw.link_lost()
    b.run(60)
    assert b.fw.mode == "local_webster"
    check_timing(b.stages)


@pytest.mark.parametrize(
    ("phase", "over", "reason"),
    [
        ("P9", {}, "unknown phase"),
        ("P2", {"intersection_id": "basmane"}, "another intersection"),
        ("P2", {"transition": {"yellow_s": 6, "all_red_s": 1}}, "yellow"),
        ("P2", {"target_phase": {"phase_id": "P2", "green_duration_s": 61}}, "green outside"),
        ("P2", {"sequence": 1}, "sequence"),
    ],
)
def test_bad_commands_are_rejected(phase, over, reason):
    b = Bench().until("green").run(1)
    b.send("P1", 10)
    result = b.send(phase, **over)
    assert result["result"] == "rejected" and reason in result["reason"]


def test_watchdog_flashes_after_one_second_and_recovers_through_all_red():
    b = Bench().until("green").run(2)
    b.board.hung = True
    b.run(0.9)
    assert b.fw.stage == "green"
    b.run(0.2)
    assert (b.fw.mode, b.fw.watchdog_ok) == ("flashing_yellow", False)
    assert set(b.board.lamps().values()) == {"flashing_yellow"}
    assert b.send("P2")["result"] == "rejected"
    b.board.hung = False
    b.run(0.1)
    assert b.fw.stage == "all_red" and b.fw.watchdog_ok
    b.until("green")


def test_interlock_locks_out_before_conflicting_greens_reach_the_lamps():
    b = Bench().until("green", "P1")
    b.board.stuck = {"north_1"}  # only green in P1
    b.run(60)  # Bench.run checks the lamps at every step
    assert (b.fw.mode, b.fw.interlock_tripped) == ("lockout", True)
    b.run(120)
    assert b.fw.mode == "lockout"  # latched


def test_every_reported_state_is_contract_valid():
    b = Bench().until("green")
    b.send("P2")
    for _ in range(40):
        build("controller_state", b.run(1).board.state(b.t), "fake-esp32-lozan")
    b.board.hung = True
    build("controller_state", b.run(2).board.state(b.t), "fake-esp32-lozan")
