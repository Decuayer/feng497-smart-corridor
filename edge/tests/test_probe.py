import asyncio
import json
from datetime import datetime, timezone

import pytest

from corridor_edge import paths
from corridor_edge.cameras.mapping import PilotArea
from corridor_edge.cameras.registry import load_registry
from corridor_edge.cli import parse_duration
from corridor_edge.probe.camera import Attempt
from corridor_edge.probe.models import ProbeRecord, ProbeSettings, Result
from corridor_edge.probe.runner import RateLimited, ServerOutage, is_conclusive, run_probe
from corridor_edge.probe.store import AlreadyRunning, RunMeta, RunStore, single_instance
from corridor_edge.probe.summary import write_summary
from corridor_edge.probe.thumbnails import contact_sheet, save_thumbnail

FAST = ProbeSettings.model_validate(
    {
        "budget_s": 4,
        "observe_s": 0.6,
        "freeze_static_s": 0.4,
        "min_fps": 10,
        "retry_pause_s": 0,
        "stop_after_cut_streams": 100,
        "outage_margin_s": 0.1,
        "stream": {"response_timeout_s": 0.5, "first_frame_timeout_s": 0.5},
    }
)


async def run(server, tmp_path, modes, rounds=1, settings=FAST, on_picture=None, run_id="t"):
    store = RunStore(tmp_path / run_id).load()
    meta = RunMeta(run_id=run_id, rounds=rounds)
    store.start(meta)
    streams = [(server.url(mode, name), ids) for mode, name, ids in modes]
    await run_probe(streams, meta, store, settings, on_picture)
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
        ("disabled", Result.NO_FRAMES, "channel_disabled"),
        ("http_500", Result.HTTP_ERROR, "status_500"),
    ],
)
async def test_each_failure_gets_its_own_result(server, tmp_path, mode, result, reason):
    store = await run(server, tmp_path, [(mode, "a", ["a"])])
    (record,) = store.complete_records()
    assert (record.result, record.reason) == (result, reason)


async def test_failures_count_while_another_stream_runs(server, tmp_path):
    modes = [("normal", "a", ["a"]), ("silent", "b", ["b"]), ("hang", "c", ["c"])]
    store = await run(server, tmp_path, modes)
    assert all(r.conclusive for r in store.records)
    assert store.rounds[0].inconclusive == []


async def test_server_outage_is_not_blamed_on_the_cameras(server, tmp_path):
    server.down = True
    store = await run(server, tmp_path, [("normal", i, [i]) for i in "abc"])
    assert not any(r.conclusive for r in store.records)
    assert store.rounds[0].inconclusive == ["a", "b", "c"]
    assert server.requests["/normal/a"] == FAST.attempts


async def test_short_outage_is_retried_in_the_same_round(server, tmp_path):
    async def outage():
        await asyncio.sleep(0.3)  # in the middle of the first attempts
        server.down = True
        await asyncio.sleep(0.5)
        server.down = False

    settings = FAST.model_copy(update={"retry_pause_s": 0.6})
    modes = [("normal", i, [i]) for i in "abcde"] + [("hang", "x", ["x"])]
    store, _ = await asyncio.gather(run(server, tmp_path, modes, settings=settings), outage())
    got = {r.camera_ids[0]: r for r in store.records}
    assert {i: got[i].result for i in "abcde"} == dict.fromkeys("abcde", Result.ONLINE)
    assert got["x"].result is Result.TIMEOUT
    assert all(r.conclusive for r in got.values())


def test_empty_reply_at_the_start_of_an_outage_is_inconclusive():
    def attempt(reason, began, ended, first=None, last=None):
        record = ProbeRecord(
            round=1,
            camera_ids=["a"],
            started_at=datetime.now(timezone.utc),
            result=Result.NO_FRAMES if first is None else Result.ONLINE,
            reason=reason,
        )
        return Attempt(record, None, began, ended, first, last)

    empty = attempt("closed_by_server", 10, 10.2)
    stopped = attempt(None, 0, 10.3, 1, 10.1)
    still_running = attempt(None, 5, 16, 6, 16)
    assert not is_conclusive(empty, [stopped], 1.0)
    assert is_conclusive(empty, [stopped, still_running], 1.0)


async def test_run_stops_when_the_server_closes_streams(server, tmp_path):
    modes = [("drop_after_n", str(i), [str(i)]) for i in range(20)]
    settings = FAST.model_copy(update={"stop_after_cut_streams": 2, "concurrency": 2})
    with pytest.raises(ServerOutage):
        await run(server, tmp_path, modes, rounds=5, settings=settings)
    assert server.requests.total() <= 3
    assert len(RunStore(tmp_path / "t").load().rounds) == 1


async def test_retries_keep_the_concurrency_cap(server, tmp_path):
    modes = [("normal", "a", ["a"])] + [("hang", str(i), [str(i)]) for i in range(8)]
    store = await run(server, tmp_path, modes)
    assert server.open_max <= FAST.concurrency
    assert all(r.conclusive for r in store.records)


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
    modes = [("http_429", str(i), [str(i)]) for i in range(20)]
    settings = FAST.model_copy(update={"concurrency": 1})
    for _ in range(2):  # a restart must not ask again either
        with pytest.raises(RateLimited):
            await run(server, tmp_path, modes, settings=settings)
    assert server.requests.total() == 3


async def test_concurrency_cap_and_user_agent(server, tmp_path):
    await run(server, tmp_path, [("normal", str(i), [str(i)]) for i in range(10)])
    assert server.open_max == 4
    assert all("izmir-smart-corridor-edge" in agent for agent in server.user_agents)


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
    assert ProbeSettings.load(paths.PROBE_CONFIG).concurrency == 4
    (tmp_path / "bad.yaml").write_text(json.dumps({"concurency": 4}))
    with pytest.raises(ValueError, match="concurency"):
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
