"""Ramp test decisions and the budget rule: no network except the local fake server."""

import asyncio
import json
from datetime import datetime, timezone

import pytest
from test_fleet_runtime import fast, sources

from corridor_edge.fleet.killswitch import KillSwitch, set_flag
from corridor_edge.fleet.ramp import RampState, ramp, write_report
from corridor_edge.fleet.sources import HARD_CEILING, check_budget


def test_ramp_goes_up_until_the_first_counted_drop_and_recommends_one_less():
    state = RampState(ceiling=3, clean_s=180)
    state.start(["a"])
    state.finish(180, None)
    assert not state.done and state.highest_clean == 1 and state.recommended == 1
    state.start(["a", "b"])
    state.finish(180, None)
    state.start(["a", "b", "c"])
    state.finish(40, "server-side drop: 1 failures on 1 cameras")
    assert state.done and state.highest_clean == 2 and state.recommended == 1
    with pytest.raises(RuntimeError):
        state.start(["a", "b", "c", "d"])


def test_ramp_never_passes_the_ceiling_and_never_recommends_it():
    state = RampState(ceiling=3, clean_s=60)
    for n in (1, 2, 3):
        state.start([f"c{i}" for i in range(n)])
        state.finish(60, None)
    assert state.done and state.highest_clean == 3 and state.recommended == 2
    with pytest.raises(ValueError):
        RampState(ceiling=HARD_CEILING + 1, clean_s=60)
    early = RampState(ceiling=2, clean_s=60)
    early.start(["a"])
    early.finish(30, None)  # stopped by the clock, not clean
    assert early.done and early.recommended == 1


def test_budget_needs_a_ramp_report(tmp_path):
    assert "default" in check_budget(1, tmp_path)
    with pytest.raises(ValueError, match="needs a ramp test"):
        check_budget(2, tmp_path)
    with pytest.raises(ValueError, match="hard ceiling"):
        check_budget(4, tmp_path)
    state = RampState(ceiling=3, clean_s=60)
    for n in (1, 2, 3):
        state.start([f"c{i}" for i in range(n)])
        state.finish(60, None)
    md, js = write_report(state, tmp_path, {}, datetime(2026, 12, 15, 10, tzinfo=timezone.utc))
    assert json.loads(js.read_text())["recommended_budget"] == 2 and "**2**" in md.read_text()
    assert "proven" in check_budget(2, tmp_path)
    with pytest.raises(ValueError, match="above what the ramp test"):
        check_budget(3, tmp_path)


async def test_ramp_against_the_fake_server_stops_at_the_first_drop(server):
    # Two good cameras, the third drops: level 3 is not clean, recommendation 1.
    srcs = sources(
        server,
        {"fake-a": "normal", "fake-b": "normal", "fake-c": "drop_after_n"},
        streams=("fake-a", "fake-b", "fake-c"),
    )
    state = await asyncio.wait_for(
        ramp(srcs, fast(1), ceiling=3, clean_minutes=0.02, pause_s=0.05), 20
    )
    assert [lvl.clean for lvl in state.levels] == [True, True, False]
    assert "server-side drop" in state.stopped and state.recommended == 1
    assert server.open_max <= 3


async def test_ramp_stops_on_403_and_on_the_kill_switch(server, tmp_path):
    srcs = sources(server, {"fake-a": "http_403", "fake-b": "normal"}, streams=("fake-a",))
    state = await asyncio.wait_for(ramp(srcs, fast(1), 2, clean_minutes=0.05, pause_s=0), 20)
    assert state.levels[0].stop_reason.startswith(("HTTP 403/429", "server-side drop"))
    assert state.level == 1
    kill = KillSwitch(tmp_path / "KILL", poll_s=0.05)
    srcs = sources(server, {"fake-a": "normal", "fake-b": "normal"}, streams=("fake-a", "fake-b"))
    asyncio.get_running_loop().call_later(0.4, set_flag, tmp_path / "KILL")
    state = await asyncio.wait_for(ramp(srcs, fast(1), 2, 1, 0, kill=kill), 5)
    assert state.levels[0].stop_reason.startswith("kill switch") and state.level == 1
