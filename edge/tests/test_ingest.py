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


def fast(**gate) -> LiveSettings:
    return LiveSettings.model_validate(
        {
            "min_fps": 1,
            "stats_every_s": 0.2,
            "gate": {"connect_gap_s": 0, "drop_limit": 100, **gate},
            "freeze": {"window_s": 0.4},
            "stream": {
                "slow_reply_s": 0.2,
                "response_timeout_s": 0.5,
                "first_frame_timeout_s": 0.5,
                "inter_frame_timeout_s": 0.6,
            },
            "health": {"backoff_initial_s": 0.05, "backoff_cap_s": 0.1, "circuit_failures": 50},
        }
    )


class Live:
    """A supervisor on the fake server, stopped after `seconds`."""

    def __init__(self, server, modes, settings=None, mode="snapshot", hz=5.0, states=None):
        sources = [Source(url=server.url(m, n), camera_ids=[n], mode=mode, hz=hz) for m, n in modes]
        self.changes = []
        self.supervisor = Supervisor(
            sources, settings or fast(), states=states, on_health=self.changes.append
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
    live = Live(server, [("normal", "a")], mode="stream", hz=5)
    supervisor = await live.run(2)
    assert server.requests["/normal/a"] == 1
    assert 7 <= supervisor.frames.peek("a").seq <= 10
    assert live.seen("a")[0] is State.ONLINE


async def test_slow_stream_is_degraded(server):
    server.interval_s = 1.5
    settings = fast()
    settings.stream.inter_frame_timeout_s = 5
    settings.freeze.window_s = 30
    live = Live(server, [("normal", "a")], settings, mode="stream")
    supervisor = await live.run(3.8)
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
    live = Live(server, modes, fast(max_connections=4, drop_limit=2), mode="stream")
    started = time.monotonic()
    supervisor = await live.run(10)
    assert time.monotonic() - started < 3  # did not wait for the normal end
    assert "server-side drops" in supervisor.gate.trip_reason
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


async def test_old_drops_are_forgotten():
    now = [0.0]
    gate = ServerGate(GateSettings(drop_limit=2, drop_window_s=10), clock=lambda: now[0])
    gate.report_drop("a", "x")
    now[0] = 11
    gate.report_drop("a", "x")
    assert not gate.tripped.is_set()
    now[0] = 12
    gate.report_drop("b", "x")
    assert gate.tripped.is_set()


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


def test_default_selection():
    registry = load_registry(paths.REGISTRY)
    sources = select_sources(
        registry, local_streams(registry), LiveSettings.load(paths.LIVE_CONFIG)
    )
    ids = [i for s in sources for i in s.camera_ids]
    assert (len(sources), len(ids)) == (13, 14)
    assert {s.mode for s in sources} == {"snapshot"}
    assert next(s.hz for s in sources if s.id == "tekel-meydani") == 2
    assert next(s.hz for s in sources if s.id == "2-kordon") == 0.2
    assert "http" not in repr(sources)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"stream_ids": ["tekel-meydani"]}, "would block the others"),
        ({"selection": {"ids": ["nope"]}}, "unknown camera ids"),
        ({"selection": {"tags": [], "ids": ["konak-pier"]}}, "selects no camera"),
    ],
)
def test_impossible_configurations_are_refused(change, message):
    registry = load_registry(paths.REGISTRY)
    with pytest.raises(ValueError, match=message):
        select_sources(registry, local_streams(registry), LiveSettings.model_validate(change))


def test_one_camera_may_stay_connected():
    registry = load_registry(paths.REGISTRY)
    settings = LiveSettings.model_validate(
        {"selection": {"tags": [], "ids": ["tekel-meydani"]}, "stream_ids": ["tekel-meydani"]}
    )
    (source,) = select_sources(registry, local_streams(registry), settings)
    assert source.mode == "stream"


def test_live_config_matches_the_defaults():
    assert LiveSettings.load(paths.LIVE_CONFIG) == LiveSettings()


def test_json_log_line():
    record = logging.LogRecord("n", logging.INFO, "f", 1, "ş %s", ("x",), None)
    assert json.loads(JsonFormatter().format(record))["message"] == "ş x"
