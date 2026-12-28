"""The fleet against the fake camera server: budget, bursts, guards, kill switch, preview.

Offline only (127.0.0.1). Short timings come from model_copy(update=...), which skips the
validation that keeps the real settings at their safe minimums (60 s per camera and so on).
"""

import asyncio
import json
import os
import signal
import time

import httpx
import pytest
from conftest import make_jpeg
from fake_mjpeg import FakeMjpegServer

from corridor_edge import paths
from corridor_edge.cameras.registry import load_registry
from corridor_edge.detect.classes import ClassMap
from corridor_edge.detect.detector import make_detector
from corridor_edge.fleet.killswitch import KillSwitch, clear_flag, set_flag
from corridor_edge.fleet.models import FleetEntry, FleetPlan
from corridor_edge.fleet.pipeline import FleetPipeline
from corridor_edge.fleet.runner import FleetSupervisor
from corridor_edge.ingest.config import LiveSettings, Source
from corridor_edge.preview.fleet import FleetPreview, select
from corridor_edge.stream.failure import Failure
from corridor_edge.telemetry.messages import validate
from corridor_edge.telemetry.sinks import JsonlSink, Sinks

REFERENCE = "tekel-meydani"


def fast(budget: int = 1, **fleet) -> LiveSettings:
    live = LiveSettings.model_validate(
        {
            "min_fps": 1,
            "gate": {"max_connections": budget, "connect_gap_s": 0.02},
            "freeze": {"window_s": 30},
            "stream": {"slow_reply_s": 0.2, "response_timeout_s": 0.5,
                       "first_frame_timeout_s": 0.4, "inter_frame_timeout_s": 0.6},
            "health": {"backoff_initial_s": 0.05, "backoff_cap_s": 0.1},
            "reconnect": {"after_drop_s": 0.1, "after_drop_jitter_s": 0},
            "model": {"kind": "stub", "max_frame_age_s": 5},
            "preview": {"port": 0 or 18090, "refresh_s": 5},
            "synthetic": True,
        }
    )  # fmt: skip
    f = live.fleet.model_copy(
        update={
            "min_interval_s": 0.3,
            "reprobe_every_s": 3600,
            "burst": live.fleet.burst.model_copy(update={"spacing_s": 0.05, "max_s": 1.0}),
            "stream_share": live.fleet.stream_share.model_copy(
                update={"hold_s": 0.6, "yield_s": 0.6}
            ),
            "kill_poll_s": 0.1,
        }
        | fleet
    )
    return live.model_copy(update={"fleet": f})


def sources(server, modes: dict[str, str], streams=(REFERENCE,)) -> list[Source]:
    return [
        Source(
            url=server.url(mode, cid),
            camera_ids=[cid],
            mode="stream" if cid in streams else "snapshot",
            hz=5 if cid in streams else 1,
        )
        for cid, mode in modes.items()
    ]


def plan_for(srcs: list[Source], probation=()) -> FleetPlan:
    return FleetPlan(
        budget=1,
        entries=[
            FleetEntry(
                id=s.id,
                mode=s.mode,
                tier=1 if s.id == REFERENCE else 2,
                expected_interval_s=60,
                probation=s.id in probation,
                reason="test",
                camera_ids=s.camera_ids,
            )
            for s in srcs
        ],
    )


async def run_for(runner, seconds: float) -> None:
    stop = asyncio.Event()
    asyncio.get_running_loop().call_later(seconds, stop.set)
    await asyncio.wait_for(runner.run(stop), seconds + 5)


def fleet_of(n: int, mode: str = "normal") -> dict[str, str]:
    return {REFERENCE: "normal"} | {f"fake-cam-{i:02d}": mode for i in range(n)}


# ---- the budget ----------------------------------------------------------------------------
@pytest.mark.parametrize("budget", [1, 2])
async def test_never_more_connections_than_the_budget(server, budget):
    modes = fleet_of(20) | {"bad-500": "http_500", "bad-drop": "drop_after_n", "bad-empty": "empty"}
    live = fast(budget)
    live.gate.stop_cameras = live.gate.stop_same_camera = 10**6  # failures keep coming here
    srcs = sources(server, modes)
    sup = FleetSupervisor(srcs, live, plan_for(srcs))
    await run_for(sup, 4)
    assert sup.gate.open_max <= budget and server.open_max <= budget
    assert sup.gate.open_now == 0
    visited = [s for s in sup.rotation.slots.values() if s.successes]
    assert len(visited) >= 10  # the rotation moved through the fleet
    if budget == 1:
        assert sup.shared  # the one stream gives the slot up now and then
        assert server.requests[f"/normal/{REFERENCE}"] >= 2


async def test_dedicated_stream_slot_when_the_budget_allows(server):
    srcs = sources(server, fleet_of(5))
    sup = FleetSupervisor(srcs, fast(2), plan_for(srcs))
    await run_for(sup, 2.5)
    assert not sup.shared and sup.workers == 1
    assert sup.gate.open_max <= 2 and server.open_max <= 2
    assert sup.expected[REFERENCE] == pytest.approx(0.5)  # 2 Hz while it keeps its slot


# ---- bursts and stopped --------------------------------------------------------------------
async def test_snapshot_bursts_reach_valid_messages_with_sampling(server, tmp_path):
    srcs = sources(server, {"fake-cam-a": "normal", "fake-cam-b": "normal"}, streams=())
    pipeline, lines = await fleet_pipeline(srcs, fast(1), tmp_path, 2.0)
    obs = [m for m in lines if m["type"] == "camera_observation"]
    assert obs
    for m in lines:
        validate(m)
        assert m["synthetic"] is True and m["payload"]["sampling"]["mode"] == "snapshot"
    p = obs[0]["payload"]
    assert p["sampling"]["burst_frames"] == 3
    assert p["lanes"] == []  # no ROI: whole-picture counts only
    # A 3-picture burst can compare pictures: stopped is a number, at most the vehicle count.
    assert isinstance(p["stopped"], int)
    assert 0 <= p["stopped"] <= sum(v or 0 for v in p["counts_by_class"].values())


async def test_one_picture_bursts_publish_null_stopped(server, tmp_path):
    live = fast(1)
    live = live.model_copy(
        update={
            "fleet": live.fleet.model_copy(
                update={"burst": live.fleet.burst.model_copy(update={"frames": 1})}
            )
        }
    )
    srcs = sources(server, {"fake-cam-a": "normal"}, streams=())
    _, lines = await fleet_pipeline(srcs, live, tmp_path, 1.2)
    obs = [m["payload"] for m in lines if m["type"] == "camera_observation"]
    assert obs and all(p["stopped"] is None for p in obs)  # unknown, never 0
    assert "burst_frames" in obs[0]["sampling"]


async def test_a_still_camera_is_frozen_on_its_second_visit(server):
    srcs = sources(server, {"fake-cam-still": "frozen"}, streams=())
    changes = []
    sup = FleetSupervisor(srcs, fast(1), plan_for(srcs), on_health=changes.append)
    await run_for(sup, 1.5)
    assert sup.rotation.slots["fake-cam-still"].successes == 1
    assert sup.rotation.slots["fake-cam-still"].failures >= 1
    assert "frozen" in [c.reason for c in changes]


# ---- guards ---------------------------------------------------------------------------------
async def test_a_dead_camera_is_its_own_fault_when_the_reference_works(server):
    modes = {REFERENCE: "normal", "fake-dead": "silent", "fake-ok": "normal"}
    srcs = sources(server, modes, streams=())
    sup = FleetSupervisor(srcs, fast(1), plan_for(srcs))
    await run_for(sup, 2.5)
    assert sup.gate.trip_reason is None
    assert sup.reference_checks >= 1 and sup.camera_faults
    assert sup.rotation.slots["fake-ok"].successes >= 2


async def test_too_many_camera_faults_stop_everything(server):
    modes = {REFERENCE: "normal"} | {f"fake-dead-{i}": "silent" for i in range(8)}
    srcs = sources(server, modes, streams=())
    sup = FleetSupervisor(srcs, fast(1, camera_fault_limit=3), plan_for(srcs))
    await run_for(sup, 6)
    assert sup.gate.trip_reason and "although the reference worked" in sup.gate.trip_reason
    assert sup.gate.open_now == 0


async def test_server_down_stops_the_fleet_after_the_reference_fails(server):
    server.down = True
    srcs = sources(server, fleet_of(4), streams=())
    sup = FleetSupervisor(srcs, fast(1), plan_for(srcs))
    await run_for(sup, 6)
    # Whichever drop rule fires first: the reference failing is never blamed on one camera.
    reason = sup.gate.trip_reason or ""
    assert "failures on 2 cameras" in reason or f"failures of {REFERENCE}" in reason
    assert sup.gate.open_now == 0


def test_persistent_stream_drop_pauses_snapshot_workers(server):
    srcs = sources(server, {REFERENCE: "normal", "fake-snap": "normal"})
    now = 100.0
    sup = FleetSupervisor(srcs, fast(1), plan_for(srcs), clock=lambda: now)
    sup.log_drop(sup.streams[0], Failure("session_rotation"), wait_s=5.0, counted=False)
    assert sup.pause_until == 0.0
    sup.log_drop(sup.streams[0], Failure("closed_by_server", server_drop=True), wait_s=60.0)
    assert sup.pause_until == 160.0


async def test_reference_check_resets_frozen_detector_between_checks(server):
    from corridor_edge.stream.reader import make_client

    srcs = sources(server, {REFERENCE: "frozen", "fake-snap": "normal"}, streams=())
    live = fast(1).model_copy(
        update={"freeze": fast(1).freeze.model_copy(update={"window_s": 0.1})}
    )
    sup = FleetSupervisor(srcs, live, plan_for(srcs))
    async with make_client(live.stream, 1) as client:
        sup.client = client
        assert await sup.reference_ok("fake-snap", "closed_by_server") is True
        await asyncio.sleep(0.15)
        assert await sup.reference_ok("fake-snap", "closed_by_server") is True


async def test_http_429_on_three_cameras_stops_and_403_is_not_asked_again(server):
    modes = {REFERENCE: "normal", "fake-forbidden": "http_403"}
    modes |= {f"fake-limited-{i}": "http_429" for i in range(3)}
    srcs = sources(server, modes, streams=())
    sup = FleetSupervisor(srcs, fast(1), plan_for(srcs))
    await run_for(sup, 4)
    assert server.requests["/http_403/fake-forbidden"] == 1
    assert sup.gate.trip_reason == "HTTP 429 on 3 cameras"


# ---- kill switch ----------------------------------------------------------------------------
async def test_kill_file_closes_every_connection_within_two_seconds(server, tmp_path):
    flag = tmp_path / "KILL"
    kill = KillSwitch(flag, poll_s=0.1)
    srcs = sources(server, fleet_of(6))
    sup = FleetSupervisor(srcs, fast(1), plan_for(srcs), kill=kill)
    task = asyncio.create_task(sup.run(asyncio.Event()))
    await asyncio.sleep(1.0)
    set_flag(flag)
    began = time.monotonic()
    await asyncio.wait_for(task, 2.0)
    assert time.monotonic() - began < 2.0
    assert sup.gate.open_now == 0 and sup.gate.trip_reason.startswith("kill_switch")
    with pytest.raises(RuntimeError, match="kill switch is set"):
        KillSwitch(flag).check_clear()  # a new run refuses to start into a kill
    assert clear_flag(flag) and not flag.exists()


@pytest.mark.skipif(not hasattr(signal, "SIGUSR1"), reason="POSIX only")
async def test_sigusr1_pulls_the_kill_switch(server, tmp_path):
    kill = KillSwitch(tmp_path / "KILL", poll_s=0.1)
    srcs = sources(server, fleet_of(3))
    sup = FleetSupervisor(srcs, fast(1), plan_for(srcs), kill=kill)
    task = asyncio.create_task(sup.run(asyncio.Event()))
    await asyncio.sleep(0.6)
    os.kill(os.getpid(), signal.SIGUSR1)
    await asyncio.wait_for(task, 2.0)
    assert "SIGUSR1" in sup.gate.trip_reason and sup.gate.open_now == 0


# ---- 60+ cameras, end to end offline --------------------------------------------------------
async def fleet_pipeline(srcs, live, tmp_path, seconds, kill=None):
    classes = ClassMap.load(paths.CLASS_MAP)
    sink = JsonlSink(tmp_path / "telemetry")
    pipeline = FleetPipeline(
        srcs,
        live,
        plan_for(srcs),
        load_registry(paths.REGISTRY),
        classes,
        make_detector(live.model, classes, paths.MODELS),
        Sinks([sink]),
        kill=kill,
    )
    await run_for(pipeline, seconds)
    lines = [json.loads(x) for f in sorted(sink.directory.glob("*.jsonl")) for x in f.open()]
    return pipeline, lines


async def test_sixty_five_cameras_offline_with_preview(tmp_path):
    fake = FakeMjpegServer(make_jpeg(0, (120, 68)), [make_jpeg(0, seed=i) for i in range(20)])
    await fake.start()
    try:
        srcs = sources(fake, fleet_of(64))
        live = fast(2)
        pipeline = await _with_preview(srcs, live, tmp_path, fake)
    finally:
        await fake.stop()
    report = pipeline.health_report()
    assert len(report["cameras"]) == 65
    assert fake.open_max <= 2 and report["fleet"]["connections_max"] <= 2
    seen = sum(1 for c in report["cameras"] if c["analysed"])
    assert seen >= 30, f"only {seen} cameras analysed"
    summary = pipeline.summary()
    assert summary["invalid_messages"] == 0 and summary["cameras_with_data"] == seen


async def _with_preview(srcs, live, tmp_path, fake):
    classes = ClassMap.load(paths.CLASS_MAP)
    sink = JsonlSink(tmp_path / "telemetry")
    pipeline = FleetPipeline(
        srcs, live, plan_for(srcs), load_registry(paths.REGISTRY), classes,
        make_detector(live.model, classes, paths.MODELS), Sinks([sink]),
    )  # fmt: skip
    preview = FleetPreview(pipeline, live.preview.model_copy(update={"port": 0}))
    preview.settings.port = 0
    await preview.start()
    stop = asyncio.Event()
    run = asyncio.create_task(pipeline.run(stop))
    try:
        await asyncio.sleep(6)
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{preview.port}") as client:
            page = await client.get("/")
            assert page.status_code == 200 and "budget" in page.text and "page 1/3" in page.text
            filtered = await client.get("/?mode=stream")
            assert "1 of 65 cameras" in filtered.text
            cid = next(iter(pipeline.latest))
            tile = await client.get(f"/tile/{cid}.jpg")
            frame = await client.get(f"/frame/{cid}.jpg")
            assert tile.headers["content-type"] == "image/jpeg"
            assert len(tile.content) < len(frame.content) or tile.content == frame.content
            detail = await client.get(f"/camera/{cid}")
            assert "lanes: []" in detail.text
            report = (await client.get("/fleet")).json()
            assert report["fleet"]["budget"] == 2 and report["fleet"]["kill_switch"] == "off"
            assert (await client.get("/camera/nope")).status_code == 404
    finally:
        stop.set()
        await asyncio.wait_for(run, 5)
        await preview.stop()
    assert preview.server.sockets is None or all(
        s.getsockname()[0] == "127.0.0.1" for s in preview.server.sockets
    )
    return pipeline


def test_preview_filters():
    cams = [
        {"camera_id": "a", "name": "Alpha", "state": "ONLINE", "mode": "stream", "has_roi": True},
        {
            "camera_id": "b",
            "name": "Beta",
            "state": "OFFLINE",
            "mode": "snapshot",
            "has_roi": False,
        },
    ]
    assert [c["camera_id"] for c in select(cams, {"state": "OFFLINE"})] == ["b"]
    assert [c["camera_id"] for c in select(cams, {"roi": "1"})] == ["a"]
    assert [c["camera_id"] for c in select(cams, {"q": "bet"})] == ["b"]
    assert [c["camera_id"] for c in select(cams, {})] == ["a", "b"]  # up first
