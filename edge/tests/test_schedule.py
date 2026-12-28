"""The unattended schedule: power, retries, guards, status file (nothing live)."""

import json
from datetime import datetime

import pytest

from corridor_edge.flow.guard import ISTANBUL
from corridor_edge.flow.schedule import GUARD_EXIT, Scheduler, Slot, load_plan


class World:
    """A clock that only moves when somebody sleeps or a command runs."""

    def __init__(self, tmp_path, slots, codes=(), run_s=600, power=lambda t: True):
        self.now = datetime(2026, 12, 24, 8, 50, tzinfo=ISTANBUL).timestamp()
        self.codes, self.commands = list(codes), []
        self.run_s = run_s
        self.status = tmp_path / "status.json"
        self.flag = tmp_path / "STOPPED"
        self.scheduler = Scheduler(
            slots, self.run, self.status, self.flag,
            power=lambda: power(self.clock_time()), clock=lambda: self.now, sleep=self.sleep,
        )  # fmt: skip

    def clock_time(self) -> str:
        return datetime.fromtimestamp(self.now, ISTANBUL).strftime("%H:%M")

    def sleep(self, seconds):
        self.now += seconds

    def run(self, command):
        self.commands.append((self.clock_time(), command))
        self.now += self.run_s
        return self.codes.pop(0) if self.codes else 0

    def state(self, name):
        return json.loads(self.status.read_text())["slots"][name]["state"]


def slot(name, start, end):
    return Slot.parse({"name": name, "date": "2026-12-24", "start": start, "end": end,
                       "command": ["record-flows", "--minutes", "{minutes}"]})  # fmt: skip


def test_waits_for_the_start_and_fills_in_the_minutes(tmp_path):
    w = World(tmp_path, [slot("morning", "09:00", "09:45")])
    assert w.scheduler.run() == 0
    assert w.commands == [("09:00", ["record-flows", "--minutes", "45"])]
    assert w.state("morning") == "done"


def test_a_slot_on_battery_starts_when_the_power_comes_back(tmp_path):
    w = World(tmp_path, [slot("morning", "09:00", "09:45")], power=lambda t: t >= "09:20")
    w.scheduler.run()
    assert w.commands == [("09:20", ["record-flows", "--minutes", "25"])]


def test_no_power_during_the_whole_slot_is_written_down_and_the_next_slot_still_runs(tmp_path):
    slots = [slot("morning", "09:00", "09:45"), slot("afternoon", "16:10", "16:55")]
    w = World(tmp_path, slots, power=lambda t: t >= "12:00")
    w.scheduler.run()
    assert "no mains power" in w.state("morning") and w.state("afternoon") == "done"
    assert [t for t, _ in w.commands] == ["16:10"]


def test_an_early_end_without_a_guard_is_tried_again_after_a_pause(tmp_path):
    w = World(tmp_path, [slot("morning", "09:00", "09:45")], codes=[1, 0], run_s=300)
    w.scheduler.run()
    assert [t for t, _ in w.commands] == ["09:00", "09:06"]  # 5 min run + 90 s pause
    assert w.state("morning") == "done"


def test_a_guard_cancels_everything_after_it_also_in_a_later_schedule(tmp_path):
    slots = [slot("morning", "09:00", "09:45"), slot("afternoon", "16:10", "16:55")]
    w = World(tmp_path, slots, codes=[GUARD_EXIT])
    assert w.scheduler.run() == GUARD_EXIT
    assert len(w.commands) == 1
    assert "guard" in w.state("morning") and "cancelled" in w.state("afternoon")
    again = World(tmp_path, [slot("afternoon", "16:10", "16:55")])
    assert again.scheduler.run() == GUARD_EXIT and again.commands == []


def test_plan_file_refuses_overlapping_slots(tmp_path):
    plan = tmp_path / "plan.yaml"
    plan.write_text(
        "slots:\n"
        "- {name: a, date: 2026-12-24, start: '09:00', end: '09:45', command: [x]}\n"
        "- {name: b, date: 2026-12-24, start: '09:40', end: '10:00', command: [x]}\n"
    )
    with pytest.raises(ValueError, match="overlap"):
        load_plan(plan)
