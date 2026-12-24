import asyncio
import json
import logging
import time
from datetime import datetime, timezone

import numpy as np
import pytest

from corridor_edge import paths
from corridor_edge.cameras.models import LocalStreams, StreamRef
from corridor_edge.cameras.registry import load_registry
from corridor_edge.cameras.state import CameraStates, Outcome
from corridor_edge.health.machine import State
from corridor_edge.ingest.config import LiveSettings, Source, select_sources
from corridor_edge.ingest.gate import GateSettings, ServerGate
from corridor_edge.ingest.slots import LatestFrames
from corridor_edge.ingest.supervisor import Supervisor
from corridor_edge.logs import JsonFormatter
from corridor_edge.stream.failure import DropWatch


def fast(**gate) -> LiveSettings:
    return LiveSettings.model_validate(
        {
            "min_fps": 1,
            "stats_every_s": 0.2,
            "gate": {"connect_gap_s": 0, "stop_cameras": 100, "stop_same_camera": 100, **gate},
            "freeze": {"window_s": 0.4},
            "stream": {
                "slow_reply_s": 0.2,
                "response_timeout_s": 0.5,
                "first_frame_timeout_s": 0.5,
                "inter_frame_timeout_s": 0.6,
            },
            "reconnect": {"after_drop_s": 0, "after_drop_jitter_s": 0},
            "health": {"backoff_initial_s": 0.05, "backoff_cap_s": 0.1, "circuit_failures": 50},
        }
    )


class Live:
    """A supervisor on the fake server, stopped after `seconds`."""

    def __init__(
        self, server, modes, settings=None, mode="snapshot", hz=5.0, states=None, drop_log=None
    ):
        sources = [Source(url=server.url(m, n), camera_ids=[n], mode=mode, hz=hz) for m, n in modes]
        self.changes = []
        self.supervisor = Supervisor(
            sources,
            settings or fast(),
            states=states,
            on_health=self.changes.append,
            drop_log=drop_log,
        )
        self.stop = asyncio.Event()

    async def run(self, seconds: float) -> Supervisor:
        asyncio.get_running_loop().call_later(seconds, self.stop.set)
        await asyncio.wait_for(self.supervisor.run(self.stop), seconds + 2)
        return self.supervisor

    def seen(self, camera_id: str) -> list[State]:
        return [c.new for c in self.changes if c.camera_id == camera_id]


async def test_snapshots_take_turns_on_one_connection(server):
    live = Live(server, [("normal", n) for n in "abcd"])
    supervisor = await live.run(1.5)
    assert server.open_max == supervisor.gate.open_max == 1
    counts = [supervisor.frames.peek(n).seq for n in "abcd"]
    assert min(counts) >= 2
    assert max(counts) - min(counts) <= 1  # fair
    assert supervisor.frames.peek("a").image.shape == (240, 320, 3)  # not the small preview


async def test_permanent_stream_is_thinned_out_to_the_wanted_rate(server):
    settings = fast()
    settings.stream.inter_frame_timeout_s = 5  # a stalled CI runner is not a dead camera
    live = Live(server, [("normal", "a")], settings, mode="stream", hz=5)

    # Waits for 8 pictures, not for a time: a stalled runner gets fewer of them in 2 s.
    async def stop_after_8():
        while not (frame := live.supervisor.frames.peek("a")) or frame.seq < 8:
            await asyncio.sleep(0.02)
        live.stop.set()

    watcher = asyncio.create_task(stop_after_8())
    start = time.monotonic()
    supervisor = await live.run(30)
    elapsed = time.monotonic() - start
    watcher.cancel()
    assert server.requests["/normal/a"] == 1
    # at most one picture every 1/5 s, plus the first one
    assert 8 <= supervisor.frames.peek("a").seq <= 5 * elapsed + 1
    states = live.seen("a")
    assert states[0] is State.ONLINE and State.DEGRADED not in states  # not slow at the start


async def test_slow_stream_is_degraded(server):
    server.interval_s = 1.5
    settings = fast()
    settings.stream.inter_frame_timeout_s = 5
    settings.freeze.window_s = 30
    live = Live(server, [("normal", "a")], settings, mode="stream")
    supervisor = await live.run(5.5)  # the rate is judged from the 4th picture on
    assert State.DEGRADED in live.seen("a")
    assert supervisor.cameras[0].health.total_failures == 0


@pytest.mark.parametrize("mode", ["frozen", "stall"])
async def test_frozen_stream_is_closed_and_retried(server, mode):
    live = Live(server, [(mode, "a")], mode="stream", hz=5)
    supervisor = await live.run(2)
    states = [s for s in live.seen("a") if s is not State.DEGRADED]
    assert states[:3] == [State.ONLINE, State.FROZEN, State.BACKOFF]
    assert server.requests[f"/{mode}/a"] >= 2
    assert not supervisor.gate.tripped.is_set()  # the camera's fault, not the server's


async def test_frozen_camera_is_found_with_snapshots(server):
    live = Live(server, [("frozen", "a")])
    await live.run(1.5)
    assert State.FROZEN in live.seen("a")


async def test_recovers_when_the_server_comes_back(server):
    live = Live(server, [("normal", "a")], mode="stream")
    loop = asyncio.get_running_loop()
    loop.call_later(0.4, lambda: setattr(server, "down", True))
    loop.call_later(1.2, lambda: setattr(server, "down", False))
    await live.run(3)
    states = live.seen("a")
    assert states.count(State.ONLINE) >= 2
    assert State.BACKOFF in states


async def test_two_server_drops_stop_all_live_connections(server):
    modes = [("normal", "a"), ("normal", "b"), ("drop_after_n", "c"), ("drop_after_n", "d")]
    live = Live(server, modes, fast(max_connections=4, stop_cameras=2), mode="stream")
    started = time.monotonic()
    supervisor = await live.run(10)
    assert time.monotonic() - started < 3  # did not wait for the normal end
    assert "failures on 2 cameras" in supervisor.gate.trip_reason
    assert supervisor.gate.open_now == 0
    assert all(c.health.state is State.OFFLINE for c in supervisor.cameras)
    before = server.requests.total()
    await asyncio.sleep(0.5)
    assert server.requests.total() == before


async def test_rate_limits_stop_everything_and_one_403_only_its_camera(server):
    live = Live(server, [("http_403", "a"), ("normal", "b")])
    supervisor = await live.run(1)
    assert server.requests["/http_403/a"] == 1
    assert supervisor.frames.peek("b").seq >= 2
    live = Live(server, [("http_429", n) for n in "vwxyz"])
    supervisor = await live.run(5)
    assert "429" in supervisor.gate.trip_reason
    assert sum(n for p, n in server.requests.items() if "429" in p) == 3


async def test_disabled_cameras_are_left_alone(server):
    states = CameraStates()
    states.note("a", Outcome.CHANNEL_DISABLED, datetime.now(timezone.utc))
    modes = [("normal", "a"), ("disabled", "b"), ("no_reply", "c"), ("normal", "d")]
    live = Live(server, modes, states=states)
    supervisor = await live.run(2.5)
    assert server.requests["/normal/a"] == 0
    assert server.requests["/disabled/b"] == 1
    assert server.requests["/no_reply/c"] == 2
    assert supervisor.frames.peek("d").seq >= 2
    assert not supervisor.gate.tripped.is_set()


async def test_garbage_and_crashes_do_not_stop_the_others(server, monkeypatch):
    live = Live(server, [("garbage", "a"), ("normal", "b"), ("normal", "c")])
    broken = live.supervisor.cameras[2]

    async def crash():
        raise RuntimeError("bug")

    monkeypatch.setattr(broken, "_connect", crash)
    supervisor = await live.run(1.5)
    assert supervisor.frames.peek("b").seq >= 2
    assert broken.health.total_failures >= 1
    assert supervisor.cameras[0].health.total_failures >= 1


async def test_logs_never_contain_the_url(server, caplog):
    caplog.set_level(logging.INFO)
    await Live(server, [("drop_after_n", "a"), ("hang", "b")]).run(1.2)
    assert "a: " in caplog.text and "stats states=" in caplog.text
    assert "127.0.0.1" not in "".join(
        r.getMessage() for r in caplog.records if r.name.startswith("corridor_edge")
    )


async def test_gate_keeps_the_pause_between_connections():
    gate = ServerGate(GateSettings(connect_gap_s=0.2))
    opened, closed = [], []

    async def use():
        async with gate.connection():
            opened.append(time.monotonic())
            await asyncio.sleep(0.05)
        closed.append(time.monotonic())

    await asyncio.gather(*(use() for _ in range(4)))
    assert all(o - c >= 0.19 for o, c in zip(opened[1:], closed, strict=False))
    assert gate.open_max == 1


def test_stop_rule():
    watch = DropWatch(window_s=10, cameras=2, same_camera=2)
    assert watch.add(0, "a") is None
    assert watch.add(11, "b") is None  # "a" is out of the window
    assert "2 cameras" in watch.add(12, "c")
    watch = DropWatch(window_s=10, cameras=2, same_camera=2)
    assert watch.add(0, "a") is None
    assert "2 failures of a" in watch.add(5, "a")


async def test_one_silent_snapshot_camera_stops_nothing(server):
    settings = fast(stop_cameras=2, stop_same_camera=5)
    live = Live(server, [("hang", "x"), ("normal", "a")], settings)
    supervisor = await live.run(1.5)
    assert not supervisor.gate.tripped.is_set()
    assert supervisor.frames.peek("a").seq >= 2
    assert live.supervisor.states.cameras["x"].reason is Outcome.NO_REPLY


async def test_persistent_stream_dropping_twice_stops_everything(server):
    live = Live(server, [("drop_after_n", "a")], fast(stop_same_camera=2), mode="stream")
    supervisor = await live.run(5)
    assert "2 failures of a" in supervisor.gate.trip_reason
    assert server.requests["/drop_after_n/a"] == 2


def test_latest_frame_slots():
    frames, image = LatestFrames(), np.zeros((2, 2, 3), np.uint8)
    now = datetime.now(timezone.utc)
    for k in range(5):
        frames.put("a", now, k, image)
    assert (len(frames), frames.overwritten) == (1, 4)
    assert frames.take("a").seq == 5
    assert frames.take("a") is None
    frames.drop("a")
    assert frames.put("a", now, 9, image).seq == 6  # numbers never go back


def local_streams(registry) -> LocalStreams:
    """Fake URLs for the committed registry; the shared stream stays shared."""
    streams = {}
    for c in registry.cameras:
        if c.has_stream:
            name = min([c.id, *c.shares_stream_with])
            streams[c.id] = StreamRef(stream_url=f"http://127.0.0.1:9/{name}", stream_uuid=name)
    return LocalStreams(streams=streams)


def test_default_is_one_stream_on_tekel():
    registry = load_registry(paths.REGISTRY)
    (source,) = select_sources(
        registry, local_streams(registry), LiveSettings.load(paths.LIVE_CONFIG)
    )
    assert (source.camera_ids, source.mode, source.hz) == (["tekel-meydani"], "stream", 2)
    assert "http" not in repr(source)


def test_other_cameras_take_at_most_one_snapshot_per_15_minutes():
    registry = load_registry(paths.REGISTRY)
    settings = LiveSettings.model_validate(
        {"selection": {"tags": ["pilot"]}, "gate": {"max_connections": 2}}
    )
    sources = select_sources(registry, local_streams(registry), settings)
    assert {s.hz for s in sources if s.mode == "snapshot"} == {1 / 900}
    with pytest.raises(ValueError, match="900"):
        LiveSettings.model_validate({"rates": {"snapshot_every_s": 60}})


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"selection": {"tags": ["pilot"]}}, "would block the others"),
        ({"selection": {"ids": ["nope"]}}, "unknown camera ids"),
        ({"selection": {"ids": ["konak-pier"]}, "stream_ids": []}, "selects no camera"),
    ],
)
def test_impossible_configurations_are_refused(change, message):
    registry = load_registry(paths.REGISTRY)
    with pytest.raises(ValueError, match=message):
        select_sources(registry, local_streams(registry), LiveSettings.model_validate(change))


def test_json_log_line():
    record = logging.LogRecord("n", logging.INFO, "f", 1, "ş %s", ("x",), None)
    assert json.loads(JsonFormatter().format(record))["message"] == "ş x"


async def test_no_fast_retry_after_a_drop_and_every_drop_is_logged(server, tmp_path):
    settings = fast(stop_same_camera=10)
    settings.reconnect.after_drop_s, settings.reconnect.after_drop_jitter_s = 0.8, 0.2
    log = tmp_path / "drops.jsonl"
    live = Live(server, [("drop_after_n", "a")], settings, mode="stream", drop_log=log)
    await live.run(1.5)
    lines = [json.loads(x) for x in log.read_text().splitlines()]
    assert len(lines) == server.requests["/drop_after_n/a"] == 2  # not 3 or more
    first, second = lines
    assert (first["camera_id"], first["reason"], first["connection"]) == (
        "a",
        "closed_by_server",
        1,
    )
    assert first["pictures"] >= 3 and 0 < first["stream_age_s"] < 1
    assert 0.8 <= first["wait_s"] <= 1.0
    gap = datetime.fromisoformat(second["ts"]) - datetime.fromisoformat(first["ts"])
    assert gap.total_seconds() >= 0.8


async def test_snapshot_skips_the_preview_and_uses_one_connection(server):
    from corridor_edge.ingest.snapshot import grab

    settings = fast().stream
    jpeg, image = await grab(server.url("normal", "a"), settings, min_height=200)
    assert image.shape == (240, 320, 3) and jpeg[:2] == b"\xff\xd8"
    assert server.requests["/normal/a"] == 1 and server.open_max == 1
    for mode in ("http_500", "garbage"):
        with pytest.raises(RuntimeError):
            await grab(server.url(mode, "b"), settings, min_height=200)


def rotating(**gate) -> LiveSettings:
    """The stop rule as live (2 failures of one camera), session rotations after 0.5 s."""
    settings = fast(stop_same_camera=2, **gate)
    settings.reconnect.rotation_min_age_s = 0.5
    settings.reconnect.after_rotation_s = settings.reconnect.after_rotation_jitter_s = 0
    return settings


async def test_session_rotation_is_logged_but_does_not_stop_the_run(server, tmp_path):
    # The real server closes healthy streams after 2-3 min; here after 0.7 s.
    log = tmp_path / "drops.jsonl"
    live = Live(server, [("close_after_0.7", "a")], rotating(), mode="stream", drop_log=log)
    supervisor = await live.run(3.5)
    assert supervisor.gate.trip_reason is None
    lines = [json.loads(x) for x in log.read_text().splitlines()]
    assert len(lines) >= 3
    assert all(x["reason"] == "session_rotation" and x["counted"] is False for x in lines)
    assert all(x["stream_age_s"] >= 0.5 and x["pictures"] > 0 for x in lines)
    assert server.requests["/close_after_0.7/a"] >= 4  # reconnected every time
    assert supervisor.cameras[0].pending_rotation is None or live.seen("a")[-1] is State.OFFLINE


async def test_an_early_close_is_still_a_real_failure(server, tmp_path):
    log = tmp_path / "drops.jsonl"
    live = Live(server, [("close_after_0.2", "a")], rotating(), mode="stream", drop_log=log)
    supervisor = await live.run(5)
    assert "2 failures of a" in supervisor.gate.trip_reason
    lines = [json.loads(x) for x in log.read_text().splitlines()]
    assert [x["counted"] for x in lines] == [True, True]
    assert all(x["reason"] == "closed_by_server" for x in lines)


async def test_short_wait_after_a_rotation_and_long_wait_after_a_failure(server, tmp_path):
    settings = rotating()
    r = settings.reconnect
    r.after_rotation_s, r.after_rotation_jitter_s, r.after_drop_s, r.after_drop_jitter_s = (
        0.3,
        0.1,
        5.0,
        1.0,
    )
    log = tmp_path / "drops.jsonl"
    live = Live(server, [("close_after_0.7", "a")], settings, mode="stream", drop_log=log)
    await live.run(3)
    lines = [json.loads(x) for x in log.read_text().splitlines()]
    assert len(lines) >= 2 and all(0.3 <= x["wait_s"] <= 0.4 for x in lines)
    assert all(x["counted"] is False for x in lines)
    real = Live(server, [("close_after_0.2", "b")], settings, mode="stream", drop_log=log)
    await real.run(1)
    first_real = json.loads(log.read_text().splitlines()[len(lines)])
    assert first_real["counted"] is True and 5.0 <= first_real["wait_s"] <= 6.0


async def test_a_rotation_counts_when_the_reconnect_fails(server, tmp_path):
    log = tmp_path / "drops.jsonl"
    settings = rotating()
    settings.reconnect.after_rotation_s = 0.5
    live = Live(server, [("close_after_0.7", "a")], settings, mode="stream", drop_log=log)
    # The server goes down between the first rotation and the reconnect: that times out.
    asyncio.get_running_loop().call_later(0.85, lambda: setattr(server, "down", True))
    started = time.monotonic()
    supervisor = await live.run(6)
    assert time.monotonic() - started < 4
    assert "2 failures of a" in supervisor.gate.trip_reason
    lines = [json.loads(x) for x in log.read_text().splitlines()]
    assert (lines[0]["reason"], lines[0]["counted"]) == ("session_rotation", False)
    assert lines[1]["reason"].startswith("timeout") and lines[1]["counted"] is True


def test_late_report_keeps_the_window_in_order():
    watch = DropWatch(window_s=10, cameras=5, same_camera=2)
    assert watch.add(100.0, "a") is None
    assert watch.add(95.0, "a").startswith("2 failures of a")
