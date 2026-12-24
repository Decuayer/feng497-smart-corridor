import asyncio
import importlib.util
import json
import time
from pathlib import Path

import pytest
from conftest import make_jpeg
from fake_mjpeg import FakeMjpegServer

from corridor_edge import paths
from corridor_edge.cameras.registry import load_registry
from corridor_edge.detect.classes import ClassMap
from corridor_edge.detect.detector import make_detector
from corridor_edge.ingest.config import LiveSettings, Source
from corridor_edge.pipeline import Pipeline, Samples
from corridor_edge.telemetry.messages import validate
from corridor_edge.telemetry.sinks import JsonlSink, Sinks


def settings(**model) -> LiveSettings:
    return LiveSettings.model_validate(
        {
            "min_fps": 1,
            "gate": {"connect_gap_s": 0},
            "freeze": {"window_s": 0.5},
            "stream": {"slow_reply_s": 0.2, "response_timeout_s": 0.5,
                       "first_frame_timeout_s": 0.5, "inter_frame_timeout_s": 0.6},
            "health": {"backoff_initial_s": 0.05, "backoff_cap_s": 0.1},
            "reconnect": {"after_drop_s": 0, "after_drop_jitter_s": 0},
            "model": {"kind": "stub", **model},
        }
    )  # fmt: skip


async def run_pipeline(server, mode, tmp_path, seconds, live=None, samples=None, **kwargs):
    live = live or settings()
    classes = ClassMap.load(paths.CLASS_MAP)
    source = Source(url=server.url(mode, "tekel-meydani"), camera_ids=["tekel-meydani"],
                    mode="stream", hz=5)  # fmt: skip
    detector = make_detector(live.model, classes, paths.MODELS)
    sink = JsonlSink(tmp_path / "telemetry")
    registry = load_registry(paths.REGISTRY)
    pipeline = Pipeline([source], live, registry, classes, detector, Sinks([sink]),
                        samples=samples, **kwargs)  # fmt: skip
    stop = asyncio.Event()
    asyncio.get_running_loop().call_later(seconds, stop.set)
    await asyncio.wait_for(pipeline.run(stop), seconds + 3)
    lines = [json.loads(x) for f in sorted(sink.directory.glob("*.jsonl")) for x in f.open()]
    return pipeline, lines


async def test_stream_to_valid_jsonl(server, tmp_path):
    start = time.monotonic()
    pipeline, lines = await run_pipeline(
        server, "normal", tmp_path, 2, samples=Samples(tmp_path / "s", 0.5)
    )
    elapsed = time.monotonic() - start  # a busy machine stops later than after 2 s
    kinds = [m["type"] for m in lines]
    assert kinds[0] == "camera_health"
    # at most one picture every 1/5 s, plus the first one
    assert 7 <= kinds.count("camera_observation") <= 5 * elapsed + 1
    for message in lines:
        validate(message)
        # The stub detector on a fake server is not a live IZUM picture.
        assert message["synthetic"] is True and message["payload"]["source"] == "synthetic"
    summary = pipeline.summary()
    assert summary["hz"]["tekel-meydani"] == pytest.approx(5, abs=1.5)
    assert summary["invalid_messages"] == summary["sink_failures"] == 0
    assert 3 <= len(list((tmp_path / "s").glob("tekel-meydani_*.jpg"))) <= 5


async def test_recovery_after_an_outage_is_in_the_telemetry(server, tmp_path):
    loop = asyncio.get_running_loop()
    loop.call_later(0.5, lambda: setattr(server, "down", True))
    loop.call_later(1.3, lambda: setattr(server, "down", False))
    live = settings()
    live.gate.stop_same_camera = 10
    pipeline, lines = await run_pipeline(server, "normal", tmp_path, 3.5, live)
    states = [m["payload"]["state"] for m in lines if m["type"] == "camera_health"]
    assert states.count("ONLINE") >= 2 and "BACKOFF" in states
    after = [m for m in lines[-5:] if m["type"] == "camera_observation"]
    assert after, "observations continue after the outage"


async def test_two_drops_of_the_stream_stop_everything(server, tmp_path):
    pipeline, lines = await run_pipeline(server, "drop_after_n", tmp_path, 5)
    assert "2 failures of tekel-meydani" in pipeline.summary()["stopped_by_guard"]
    assert lines[-1]["payload"]["reason"] == "server_guard"


def test_env_overrides(tmp_path):
    env = {"EDGE_LIVE__GATE__STOP_WINDOW_S": "600", "EDGE_LIVE__MODEL__DEVICE": "mps",
           "EDGE_LIVE__SELECTION__IDS": '["2-kordon"]', "OTHER": "x"}  # fmt: skip
    live = LiveSettings.load(paths.LIVE_CONFIG, env)
    assert (live.gate.stop_window_s, live.model.device, live.selection.ids) == (
        600,
        "mps",
        ["2-kordon"],
    )
    with pytest.raises(ValueError, match="threads"):
        LiveSettings.load(paths.LIVE_CONFIG, {"EDGE_LIVE__MODEL__THREADS": "0"})


def test_live_config_matches_the_defaults():
    loaded = LiveSettings.load(paths.LIVE_CONFIG, {})
    defaults = LiveSettings()
    # Only the connection budget may differ: the code default stays 1 (safe without a ramp
    # report); configs/live.yaml takes the budget a ramp test recommended (test_fleet_plan).
    assert defaults.gate.max_connections == 1
    defaults.gate.max_connections = loaded.gate.max_connections
    # ... and the offline count has its own, larger model (reports/flows/README.md)
    assert defaults.offline_model is None
    defaults.offline_model = loaded.offline_model
    assert loaded == defaults


needs_yolo = pytest.mark.skipif(
    importlib.util.find_spec("ultralytics") is None, reason='needs pip install -e ".[yolo]"'
)


@needs_yolo
async def test_real_yolo_sees_the_bus(tmp_path):
    import ultralytics

    bus = (Path(ultralytics.__file__).parent / "assets" / "bus.jpg").read_bytes()
    fake = FakeMjpegServer(make_jpeg(0, (120, 68)), [bus], interval_s=0.1)
    await fake.start()
    try:
        live = settings(kind="yolo", device="cpu", threads=2)
        live.freeze.window_s = 30  # the same picture again and again
        pipeline, lines = await run_pipeline(fake, "normal", tmp_path, 4, live)
    finally:
        await fake.stop()
    observations = [m["payload"] for m in lines if m["type"] == "camera_observation"]
    assert observations
    first = observations[0]
    assert first["counts_by_class"]["bus"] >= 1
    assert first["counts_by_class"]["fire_truck"] is None
    assert first["model"]["name"] == "yolov8n" and len(first["model"]["weights_hash"]) == 16
    assert pipeline.summary()["inference_ms_p50"] > 0


async def test_flow_bins_ride_on_observations_of_persistent_streams(server, tmp_path):
    from corridor_edge.roi.models import Roi

    rois = {"tekel-meydani": Roi.load(paths.ROI / "tekel-meydani.yaml")}
    # Bins follow the clock: a run over a full minute would complete one.
    if (left := 60 - time.time() % 60) < 15:
        await asyncio.sleep(left)
    pipeline, lines = await run_pipeline(server, "normal", tmp_path, 1, rois=rois)
    engine = pipeline.flows["tekel-meydani"]
    assert all("flow" not in m["payload"] for m in lines)  # no bin completed in 1 s
    # Two bins complete at once: they go out one per observation, each once.
    lane = rois["tekel-meydani"].lanes[0].id
    row = {"lane_id": lane, "inbound": 3, "outbound": 0, "inbound_by_class": {"car": 3},
           "flow_veh_h": 180.0, "mean_queue_m": None}  # fmt: skip
    block = {"method": "tracking_count_line", "window_s": 60, "bin_start": "2026-12-18T06:00:00Z",
             "observed_s": 60.0, "coverage": 1.0, "gaps": 0, "lanes": [row]}  # fmt: skip
    five = {**block, "window_s": 300, "observed_s": 290.0, "coverage": 0.967}
    engine.completed = lambda t: [five, block] if not getattr(engine, "_done", False) else []
    frame, detections, _ = pipeline.latest["tekel-meydani"]
    first = pipeline._flow(frame, detections)
    engine._done = True
    assert first == five and pipeline._flow(frame, detections) == block
    assert pipeline._flow(frame, detections) is None
    msg = pipeline.messages.observation(frame, detections, 1.0, pipeline.health["tekel-meydani"],
                                        flow=first)  # fmt: skip
    validate(msg)


async def test_no_flow_counting_without_a_persistent_stream_or_when_off(server, tmp_path):
    from corridor_edge.roi.models import Roi

    rois = {"tekel-meydani": Roi.load(paths.ROI / "tekel-meydani.yaml")}
    off = settings()
    off.flow_counting = False
    pipeline, _ = await run_pipeline(server, "normal", tmp_path, 0.5, live=off, rois=rois)
    assert pipeline.flows == {}
    snap = settings()
    snap.stream_ids = []
    pipeline, _ = await run_pipeline(server, "normal", tmp_path / "b", 0.5, live=snap, rois=rois)
    assert pipeline.flows == {}
