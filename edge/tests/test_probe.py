import json
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone

import pytest

from corridor_edge import paths
from corridor_edge.cameras.mapping import PilotArea
from corridor_edge.cameras.registry import load_registry
from corridor_edge.cameras.state import CameraStates, Outcome
from corridor_edge.cli import parse_duration
from corridor_edge.probe.models import ProbeSettings, Result
from corridor_edge.probe.runner import RateLimited, RoundGap, ServerDrop, run_probe
from corridor_edge.probe.store import AlreadyRunning, RunMeta, RunStore, single_instance
from corridor_edge.probe.summary import write_summary
from corridor_edge.probe.thumbnails import contact_sheet, save_thumbnail

FAST = ProbeSettings.model_validate(
    {
        "budget_s": 4,
        "observe_s": 0.6,
        "freeze_static_s": 0.4,
        "min_fps": 10,
        "pause_s": 0,
        "reference_id": "ref",
        "stream": {"slow_reply_s": 0.2, "response_timeout_s": 0.5, "first_frame_timeout_s": 0.5},
    }
)


async def run(server, tmp_path, modes, rounds=1, settings=FAST, run_id="t", drop=False, **kwargs):
    store = RunStore(tmp_path / run_id).load()
    meta = RunMeta(run_id=run_id, rounds=rounds)
    store.start(meta)
    streams = [(server.url(mode, name), ids) for mode, name, ids in modes]
    with pytest.raises(ServerDrop) if drop else nullcontext():
        await run_probe(streams, meta, store, settings, **kwargs)
    return store


@pytest.mark.parametrize(
    ("mode", "result", "reason"),
    [
        ("normal", Result.ONLINE, None),
        ("frozen", Result.DEGRADED, "frozen_unconfirmed"),
        ("stall", Result.DEGRADED, "frozen_unconfirmed"),
        ("slow", Result.DEGRADED, "low_fps"),
        ("drop_after_n", Result.DEGRADED, "closed_by_server"),
        ("silent", Result.NO_FRAMES, None),
        ("hang", Result.TIMEOUT, None),
        ("garbage", Result.DECODE_ERROR, None),
        ("no_reply", Result.NO_FRAMES, "no_reply"),
        ("empty", Result.NO_FRAMES, "closed_by_server"),
        ("disabled", Result.NO_FRAMES, "channel_disabled"),
        ("http_500", Result.HTTP_ERROR, "status_500"),
    ],
)
async def test_each_failure_gets_its_own_result(server, tmp_path, mode, result, reason):
    store = await run(server, tmp_path, [(mode, "a", ["a"])])
    (record,) = store.complete_records()
    assert (record.result, record.reason) == (result, reason)
    assert record.conclusive


@pytest.mark.parametrize("mode", ["drop_after_n", "empty", "hang", "http_500"])
async def test_one_failing_camera_only_marks_that_camera(server, tmp_path, mode):
    states = CameraStates()
    modes = [("normal", "a", ["a"]), (mode, "b", ["b"]), ("normal", "c", ["c"])]
    store = await run(server, tmp_path, modes, states=states)
    assert [r.camera_ids[0] for r in store.complete_records()] == ["a", "b", "c"]
    assert all(r.conclusive for r in store.complete_records())
    if mode != "drop_after_n":
        assert states.cameras["b"].reason is Outcome.NO_REPLY


async def test_reference_camera_is_checked_right_after_a_failure(server, tmp_path):
    modes = [("normal", "a", ["a"]), ("hang", "b", ["b"]), ("normal", "ref", ["ref"])]
    store = await run(server, tmp_path, modes)
    assert [r.camera_ids[0] for r in store.records] == ["a", "b", "ref"]
    assert server.requests["/normal/ref"] == 1  # not asked twice in one round


async def test_reference_failing_too_stops_the_run(server, tmp_path):
    modes = [("hang", "b", ["b"]), ("normal", "c", ["c"]), ("hang", "ref", ["ref"])]
    store = await run(server, tmp_path, modes, rounds=3, drop=True)
    assert [r.camera_ids[0] for r in store.records] == ["b", "ref"]
    assert sorted(store.rounds[0].inconclusive) == ["b", "ref"]
    assert not any(r.conclusive for r in store.complete_records())


async def test_two_failing_cameras_stop_the_run(server, tmp_path):
    settings = FAST.model_copy(update={"reference_id": None})
    modes = [("empty", "a", ["a"]), ("http_500", "b", ["b"]), ("normal", "c", ["c"])]
    await run(server, tmp_path, modes, settings=settings, drop=True)
    assert "/normal/c" not in server.requests


async def test_one_connection_at_a_time_with_pauses(server, tmp_path):
    settings = FAST.model_copy(update={"pause_s": 0.2})
    modes = [("normal", str(i), [str(i)]) for i in range(4)]
    store = await run(server, tmp_path, modes, settings=settings)
    assert server.open_max == 1
    starts = [r.started_at for r in store.records]
    gaps = [(b - a).total_seconds() for a, b in zip(starts, starts[1:], strict=False)]
    assert min(gaps) >= FAST.observe_s + 0.2
    assert [r.camera_ids[0] for r in store.records] == ["0", "1", "2", "3"]
    assert all("izmir-smart-corridor-edge" in agent for agent in server.user_agents)


async def test_disabled_and_silent_cameras_are_skipped(server, tmp_path):
    states = CameraStates()
    modes = [("disabled", "a", ["a"]), ("no_reply", "b", ["b"]), ("normal", "c", ["c"])]
    await run(server, tmp_path, modes, rounds=4, states=states)
    assert server.requests == {"/disabled/a": 1, "/no_reply/b": 2, "/normal/c": 4}
    assert not states.cameras["c"].disabled


def test_camera_state_is_rechecked_after_a_day(tmp_path):
    now = datetime.now(timezone.utc)
    states = CameraStates()
    states.note("a", Outcome.NO_REPLY, now)
    assert not states.skip("a", now)
    states.note("a", Outcome.NO_REPLY, now)
    states.save(tmp_path / "state.yaml")
    states = CameraStates.load(tmp_path / "state.yaml")
    assert states.skip("a", now + timedelta(hours=23))
    assert not states.skip("a", now + timedelta(hours=24))
    states.note("a", Outcome.WORKS, now)
    states.note("a", Outcome.NO_REPLY, now)  # only replies missed in a row count
    assert not states.skip("a", now)


async def test_round_gap_holds_over_different_runs(server, tmp_path):
    starts = []
    for run_id in ("one", "two"):
        gap = RoundGap(tmp_path / "last", 1.5)
        store = await run(server, tmp_path, [("normal", "a", ["a"])], run_id=run_id, gap=gap)
        starts.append(store.records[0].started_at)
    assert (starts[1] - starts[0]).total_seconds() >= 1.4


async def test_connection_refused(server, tmp_path):
    await server.stop()
    store = await run(server, tmp_path, [("normal", "a", ["a"])])
    assert store.records[0].result is Result.HTTP_ERROR
    assert store.records[0].error_class == "ConnectError"


async def test_preview_frame_does_not_set_the_resolution(server, tmp_path):
    record = (await run(server, tmp_path, [("stall", "a", ["a"])])).records[0]
    assert (record.width, record.height) == (320, 240)


async def test_frozen_needs_two_rounds(server, tmp_path):
    store = await run(server, tmp_path, [("frozen", "a", ["a"])], rounds=2)
    assert [r.result for r in store.records] == [Result.DEGRADED, Result.FROZEN]


async def test_an_old_flag_confirms_nothing(server, tmp_path):
    settings = FAST.model_copy(update={"confirm_max_age_s": 0.01})
    store = await run(server, tmp_path, [("frozen", "a", ["a"])], rounds=2, settings=settings)
    assert [r.result for r in store.records] == [Result.DEGRADED, Result.DEGRADED]


@pytest.mark.parametrize("status", ["http_403", "http_429"])
async def test_blocked_camera_is_never_asked_again(server, tmp_path, status):
    modes = [(status, "a", ["a"]), ("normal", "b", ["b"])]
    await run(server, tmp_path, modes, rounds=3)
    assert server.requests[f"/{status}/a"] == 1
    assert server.requests["/normal/b"] == 3


async def test_run_stops_when_several_cameras_are_rate_limited(server, tmp_path):
    modes = [("http_429", str(i), [str(i)]) for i in range(20)]  # 429 is no server failure
    for _ in range(2):  # a restart must not ask again either
        with pytest.raises(RateLimited):
            await run(server, tmp_path, modes)
    assert server.requests.total() == 3


async def test_resume_continues_and_repeats_the_interrupted_round(server, tmp_path):
    modes = [("normal", "a", ["a"])]
    await run(server, tmp_path, modes, rounds=2)
    log = tmp_path / "t" / "rounds.jsonl"
    lines = log.read_text().splitlines()
    log.write_text("\n".join(lines[:3]) + "\n" + lines[3][:20])  # killed while writing
    store = await run(server, tmp_path, modes, rounds=3)
    assert [r.round for r in store.rounds] == [1, 2, 3]
    assert len(RunStore(tmp_path / "t").load().complete_records()) == 3
    await run(server, tmp_path, modes, rounds=3)
    assert server.requests.total() == 4  # a complete run asks for nothing


async def test_raw_results_hold_no_url(server, tmp_path):
    await run(server, tmp_path, [("normal", "a", ["a"]), ("hang", "b", ["b"])])
    assert "127.0.0.1" not in (tmp_path / "t" / "rounds.jsonl").read_text()


def test_only_one_instance(tmp_path):
    with single_instance(tmp_path / "lock"):
        with pytest.raises(AlreadyRunning), single_instance(tmp_path / "lock"):
            pass
    with single_instance(tmp_path / "lock"):
        pass


async def test_summary_and_contact_sheet(server, tmp_path):
    registry = load_registry(paths.REGISTRY)
    shared = ["cumhuriyet-meydani", "gumruk-borsa"]
    pictures = tmp_path / "pictures"
    store = await run(
        server,
        tmp_path,
        [("normal", "a", shared), ("frozen", "b", ["tekel-meydani"])],
        rounds=2,
        on_picture=lambda r, image: save_thumbnail(image, pictures / f"{r.camera_ids[0]}.jpg"),
    )
    md, table = write_summary(registry, store, tmp_path)
    text = md.read_text(encoding="utf-8")
    assert "2 complete of 2 planned" in text
    assert "3 cameras, 2 unique streams" in text
    (tekel,) = [line for line in text.splitlines() if "`tekel-meydani`" in line]
    assert tekel.startswith("| ⚠ ")
    assert len(table.read_text(encoding="utf-8").splitlines()) == 4
    area = PilotArea.load(paths.INTERSECTIONS)
    assert contact_sheet(registry, area, pictures, tmp_path / "sheet.jpg") == 3


def test_settings_file_is_valid_and_typos_are_refused(tmp_path):
    assert ProbeSettings.load(paths.PROBE_CONFIG) == ProbeSettings()
    (tmp_path / "bad.yaml").write_text(json.dumps({"pause": 4}))
    with pytest.raises(ValueError, match="pause"):
        ProbeSettings.load(tmp_path / "bad.yaml")


def test_durations():
    assert [parse_duration(t) for t in ("90s", "10m", "6h")] == [90, 600, 21600]


@pytest.mark.live
async def test_one_real_camera(tmp_path):
    from corridor_edge.cameras.registry import load_streams

    ref = load_streams(paths.STREAMS_LOCAL).streams["tekel-meydani"]
    store = RunStore(tmp_path / "live")
    meta = RunMeta(run_id="live", rounds=1)
    store.start(meta)
    await run_probe([(ref.stream_url, ["tekel-meydani"])], meta, store, ProbeSettings())
    assert store.records[0].http_status == 200
