"""Flow counting: tracker, count lines, bins, recorder and offline run (no network, no YOLO)."""

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from test_pipeline import settings

from corridor_edge import paths
from corridor_edge.detect.detector import Detection
from corridor_edge.flow.bins import FlowBins, LaneSample
from corridor_edge.flow.counter import CountLine, Crossing, LineCounter
from corridor_edge.flow.engine import FlowEngine
from corridor_edge.flow.guard import Ledger, next_opening, plan_minutes, window_reason
from corridor_edge.flow.offline import run_offline
from corridor_edge.flow.recorder import FlowRecording, FrameWriter
from corridor_edge.flow.tracker import Tracker, TrackerSettings, iou_matrix
from corridor_edge.ingest.config import Source
from corridor_edge.ingest.supervisor import Supervisor
from corridor_edge.roi.models import Lane, Roi

T0 = 1_766_000_040.0  # a UNIX time on a full minute (bins start on full minutes)
HZ = 8


def car(x: float, y: float, w: float = 60, h: float = 40, conf: float = 0.8, cls="car"):
    """A box whose bottom centre (the anchor) is at (x, y)."""
    return Detection(cls, conf, (x - w / 2, y - h, x + w / 2, y))


def roi(lines=None) -> Roi:
    """Two lanes side by side on an 800 x 480 picture, traffic going down the picture."""
    return Roi(
        camera_id="cam",
        image_size=(800, 480),
        drawn_on="test",
        drawn_by="test",
        drawn_at="2026-12-18",
        lanes=[
            Lane(id="a_1", approach="north", polygon=[(0, 0), (400, 0), (400, 480), (0, 480)]),
            Lane(id="a_2", approach="north", polygon=[(400, 0), (800, 0), (800, 480), (400, 480)]),
        ],
        count_lines=lines
        or [
            CountLine(id="l1", lane="a_1", points=((0, 300), (400, 300)), inbound="positive"),
            CountLine(id="l2", lane="a_2", points=((400, 300), (800, 300)), inbound="positive"),
        ],
    )


def drive(engine: FlowEngine, paths_by_frame, t0=T0, hz=HZ, size=(800, 480)):
    """paths_by_frame: list of detection lists, one per picture."""
    out = []
    for i, dets in enumerate(paths_by_frame):
        out += engine.process(dets, t0 + i / hz, *size)
    return out


def straight(x, y0, y1, frames, **kw):
    return [[car(x, y0 + (y1 - y0) * i / (frames - 1), **kw)] for i in range(frames)]


# ---- tracker -------------------------------------------------------------------------------
def test_iou_matrix():
    m = iou_matrix(
        __import__("numpy").array([[0, 0, 10, 10.0]]),
        __import__("numpy").array([[0, 0, 10, 10.0], [5, 0, 15, 10.0], [20, 20, 30, 30.0]]),
    )
    assert m[0, 0] == 1 and abs(m[0, 1] - 1 / 3) < 1e-9 and m[0, 2] == 0


def test_tracker_keeps_one_id_for_a_moving_vehicle_at_8_hz():
    tracker = Tracker()
    ids = set()
    # 40 px per picture (320 px/s near the camera): IoU between pictures stays low
    for i in range(12):
        tracks = tracker.update([car(200, 100 + 40 * i)], T0 + i / HZ)
        ids |= {t.id for t in tracks}
    assert len(ids) == 1
    assert tracker.confirmed()[0].hits == 12


def test_low_confidence_detection_continues_a_track_but_starts_none():
    tracker = Tracker(TrackerSettings(high_conf=0.5, low_conf=0.1))
    tracker.update([car(200, 100)], T0)
    tracker.update([car(200, 110, conf=0.2)], T0 + 0.125)  # partly hidden
    assert len(tracker.tracks) == 1 and tracker.tracks[0].hits == 2
    tracker.update([car(600, 100, conf=0.2)], T0 + 0.25)  # unknown and weak: no new track
    assert len(tracker.tracks) == 1


def test_lost_tracks_end_after_max_lost_s():
    tracker = Tracker(TrackerSettings(max_lost_s=0.5))
    tracker.update([car(200, 100)], T0)
    tracker.update([], T0 + 0.4)
    assert len(tracker.tracks) == 1
    tracker.update([], T0 + 0.6)
    assert tracker.tracks == [] and len(tracker.removed) == 1


def test_class_is_the_majority_vote():
    tracker = Tracker()
    for i, cls in enumerate(["light_commercial", "car", "car", "car"]):
        tracker.update([car(200, 100 + 5 * i, cls=cls)], T0 + i / HZ)
    assert tracker.tracks[0].cls == "car"


# ---- count lines ---------------------------------------------------------------------------
def test_a_vehicle_crossing_counts_once_inbound_in_its_lane():
    engine = FlowEngine(roi())
    crossings = drive(engine, straight(200, 150, 450, 20))
    assert [(c.lane, c.direction, c.cls) for c in crossings] == [("a_1", "inbound", "car")]


def test_direction_against_the_inbound_side_is_outbound():
    engine = FlowEngine(roi())
    crossings = drive(engine, straight(600, 450, 150, 20))
    assert [(c.lane, c.direction) for c in crossings] == [("a_2", "outbound")]


def test_two_vehicles_side_by_side_count_in_their_own_lanes():
    engine = FlowEngine(roi())
    left, right = straight(200, 150, 450, 20), straight(600, 120, 440, 20)
    frames = [a + b for a, b in zip(left, right, strict=True)]
    crossings = drive(engine, frames)
    assert sorted(c.lane for c in crossings) == ["a_1", "a_2"]


def test_jitter_around_the_line_is_counted_once():
    engine = FlowEngine(roi())
    ys = [280, 290, 305, 295, 310, 298, 312, 320, 330]  # stop-and-go on the line
    crossings = drive(engine, [[car(200, y)] for y in [200, 240, 260, *ys]])
    assert len(crossings) == 1


def test_crossing_of_an_unconfirmed_track_waits_and_counts_with_its_own_time():
    engine = FlowEngine(roi())  # min_hits 3
    frames = [[car(200, 280)], [car(200, 320)], [car(200, 360)]]
    crossings = drive(engine, frames)
    assert len(crossings) == 1
    assert crossings[0].t == pytest.approx(T0 + 1 / HZ)  # the crossing, not the confirmation


def test_a_short_spurious_track_that_crosses_is_not_counted():
    engine = FlowEngine(roi())
    frames = [[car(200, 280)], [car(200, 320)], [], [], [], [], [], [], [], [], [], [], []]
    assert drive(engine, frames) == []
    assert engine.counter.pending == {}  # forgotten when the track ended


def test_reconnect_gap_neither_counts_twice_nor_invents_a_crossing():
    engine = FlowEngine(roi())
    drive(engine, straight(200, 150, 290, 8))  # seen before the line, then the stream closes
    engine.gap()
    later = T0 + 15  # back after 15 s: the vehicle is below the line now
    crossings = drive(engine, straight(200, 330, 450, 8), t0=later)
    assert crossings == []  # crossed during the gap: missed, never guessed
    row = engine.rows(60)[0]
    assert row["gaps"] == 0 or row["gaps"] == 1
    assert row["observed_s"] < 3  # the 15 s gap is not observed time


def test_count_lines_scale_to_the_picture_size():
    engine = FlowEngine(roi())
    frames = [[car(400, 300 * 2 * i / 19 + 0)] for i in range(20)]  # 1600 x 960 picture
    crossings = drive(engine, frames, size=(1600, 960))
    assert len(crossings) == 1 and crossings[0].lane == "a_1"


def test_line_counter_ignores_moves_that_pass_beside_the_segment():
    line = CountLine(id="l", lane="a_1", points=((0, 300), (100, 300)), inbound="positive")
    counter = LineCounter([line], (800, 480), min_hits=1, margin_px=0)
    counter.fit(800, 480)
    tracker = Tracker(TrackerSettings(min_hits=1))
    out = []
    for i in range(10):
        out += counter.update(tracker.update([car(300, 200 + 20 * i)], T0 + i / HZ))
    assert out == []


# ---- bins ----------------------------------------------------------------------------------
def test_bins_flow_per_hour_and_coverage():
    bins = FlowBins(["a_1"], 60)
    for i in range(60 * HZ):  # one full minute at 8 Hz
        bins.frame(T0 + i / HZ, {"a_1": LaneSample(2, 1)})
    for k in range(5):
        bins.crossing(Crossing("l", "a_1", k, "car", T0 + 10 + k, "inbound", (0, 0)))
    bins.crossing(Crossing("l", "a_1", 9, "bus", T0 + 30, "outbound", (0, 0)))
    row = next(r for r in bins.rows("cam") if r["observed_s"] > 50)
    lane = row["lanes"][0]
    assert lane["inbound"] == 5 and lane["outbound"] == 1
    assert lane["inbound_by_class"] == {"car": 5}
    assert lane["mean_stopped"] == 1 and lane["mean_queue_m"] == 7.5


def test_bin_with_little_observation_has_no_flow_not_zero():
    bins = FlowBins(["a_1"], 60, min_coverage=0.5)
    for i in range(10 * HZ):  # 10 s only
        bins.frame(T0 + i / HZ, {"a_1": LaneSample(0, 0)})
    assert bins.rows("cam")[0]["lanes"][0]["flow_veh_h"] is None


# ---- guard ---------------------------------------------------------------------------------
IST = timezone(timedelta(hours=3))


def test_live_window_weekdays_9_to_17_istanbul():
    assert window_reason(datetime(2026, 12, 18, 9, 0, tzinfo=IST)) is None  # Friday
    assert "outside" in window_reason(datetime(2026, 12, 18, 8, 59, tzinfo=IST))
    assert "outside" in window_reason(datetime(2026, 12, 18, 17, 0, tzinfo=IST))
    assert "weekend" in window_reason(datetime(2026, 12, 19, 12, 0, tzinfo=IST))
    opens = next_opening(datetime(2026, 12, 18, 18, 0, tzinfo=IST))
    assert (opens.day, opens.hour) == (21, 9)  # Monday


def test_session_is_clipped_to_17_and_the_budget(tmp_path):
    ledger = Ledger(tmp_path / "l.json", "b", 120)
    minutes, why = plan_minutes(datetime(2026, 12, 18, 16, 40, tzinfo=IST), 45, 45, ledger)
    assert why is None and minutes == pytest.approx(20)
    ledger.add({"minutes": 110})
    minutes, why = plan_minutes(datetime(2026, 12, 18, 12, 0, tzinfo=IST), 45, 45, ledger)
    assert minutes == pytest.approx(10)
    ledger.add({"minutes": 10})
    assert "used up" in plan_minutes(datetime(2026, 12, 18, 12, 0, tzinfo=IST), 45, 45, ledger)[1]
    assert "outside" in plan_minutes(datetime(2026, 12, 18, 7, 0, tzinfo=IST), 45, 45, ledger)[1]


# ---- recorder and offline run against the fake MJPEG server ---------------------------------
async def record(server, mode, tmp_path, seconds, live):
    source = Source(url=server.url(mode, "tekel-meydani"), camera_ids=["tekel-meydani"],
                    mode="stream", hz=8)  # fmt: skip
    supervisor = Supervisor([source], live)
    writer = FrameWriter(tmp_path / "session")
    recording = FlowRecording(supervisor, writer, "tekel-meydani")
    stop = asyncio.Event()
    asyncio.get_running_loop().call_later(seconds, stop.set)
    await asyncio.wait_for(recording.run(stop), seconds + 5)
    writer.close()
    rows = [json.loads(x) for x in (tmp_path / "session" / "index.jsonl").open()]
    return recording, rows


async def test_recorder_saves_pictures_with_index_and_marks_reconnects(server, tmp_path):
    live = settings()
    live.reconnect.rotation_min_age_s = 0.3
    live.reconnect.after_rotation_s = 0
    live.reconnect.after_rotation_jitter_s = 0
    recording, rows = await record(server, "close_after_0.8", tmp_path, 2.5, live)
    assert len(rows) >= 8
    assert all((tmp_path / "session" / r["file"]).exists() for r in rows)
    assert [r["seq"] for r in rows] == sorted(r["seq"] for r in rows)
    assert len({r["connection"] for r in rows}) >= 2  # a session rotation: a new connection
    assert recording.stop_reason is None


async def test_recorder_stops_at_the_first_counted_drop(server, tmp_path):
    live = settings()
    live.gate.stop_same_camera = 1
    live.gate.stop_cameras = 1
    recording, _ = await record(server, "close_after_0.3", tmp_path, 3, live)
    assert recording.stop_reason and "server guard" in recording.stop_reason


async def test_recorder_stops_on_http_403(server, tmp_path):
    recording, rows = await record(server, "http_403", tmp_path, 3, settings())
    assert rows == [] and "status_403" in recording.stop_reason


class MovingCarDetector:
    """Fake detector: one car that drives down the picture, a new car every 24 pictures."""

    name, device, weights_hash = "fake", "cpu", "fake0001"

    def __init__(self, index):
        self.y = {}
        for k, row in enumerate(index):
            self.y[row["file"]] = 60 + (k % 24) * 18  # 60 .. 474: crosses y=300 once per car
        self.calls = 0

    def predict(self, images):
        out = []
        for _ in images:
            y = list(self.y.values())[self.calls]
            self.calls += 1
            out.append([car(200, y)])
        return out


def test_offline_run_counts_and_writes_bins(tmp_path):
    import cv2
    import numpy as np

    session = tmp_path / "s"
    (session / "frames").mkdir(parents=True)
    rows = []
    for k in range(96):  # 12 s at 8 Hz, one connection
        name = f"frames/{k + 1:07d}.jpg"
        cv2.imwrite(str(session / name), np.zeros((480, 800, 3), np.uint8))
        rows.append({"seq": k + 1, "t": T0 + k / HZ, "file": name, "connection": 1,
                     "width": 800, "height": 480})  # fmt: skip
    (session / "index.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    summary = run_offline(session, roi(), MovingCarDetector(rows))
    assert summary["lanes"]["a_1"]["inbound"] == 4  # 96 / 24 cars
    assert summary["gaps"] == 0 and summary["pictures"] == 96
    assert (session / "flows_1min.jsonl").exists() and (session / "crossings.csv").exists()
    # the detections are cached: a second run needs no detector calls
    again = MovingCarDetector(rows)
    run_offline(session, roi(), again)
    assert again.calls == 0


def test_the_committed_tekel_roi_has_a_count_line_per_lane():
    tekel = Roi.load(paths.ROI / "tekel-meydani.yaml")
    assert {line.lane for line in tekel.count_lines} == {lane.id for lane in tekel.lanes}


# ---- live: completed bins as contract `flow` blocks -------------------------------------------
def test_completed_bins_are_valid_contract_blocks_sent_once():
    engine = FlowEngine(roi())
    drive(engine, straight(200, 150, 450, 20))  # one car crosses lane a_1 at the start
    idle = [[] for _ in range(70 * HZ)]  # then 70 s without vehicles: minute 1 is complete
    drive(engine, idle, t0=T0 + 20 / HZ)
    t = T0 + 20 / HZ + 70
    blocks = engine.completed(t)
    # T0 + 60 s is also a 5-minute boundary: both bins are complete, the 5-minute one first.
    assert [b["window_s"] for b in blocks] == [300, 60]
    first = blocks[1]
    assert first["method"] == "tracking_count_line" and 0 < first["coverage"] <= 1
    a1 = next(lane for lane in first["lanes"] if lane["lane_id"] == "a_1")
    assert a1["inbound"] == 1 and a1["inbound_by_class"] == {"car": 1}
    assert engine.completed(t) == []  # each bin once
    schema = json.loads(
        (paths.CONTRACT_SCHEMAS / "camera_observation.schema.json").read_text("utf-8")
    )["properties"]["flow"]
    import jsonschema

    jsonschema.validate(first, schema)


# ---- `run --budget-id`: the live demo is counted and limited like the recorder -----------------
def _run_cli(monkeypatch, tmp_path, when: datetime, args: list[str]):
    """`corridor_edge run` with the camera files replaced and the clock fixed; records whether a
    pipeline (a connection) was ever built."""
    from typer.testing import CliRunner

    import corridor_edge.cameras.registry as registry
    import corridor_edge.detect.detector as detector
    import corridor_edge.flow.recorder as recorder
    import corridor_edge.ingest.config as ingest
    import corridor_edge.pipeline as pipeline
    from corridor_edge import paths
    from corridor_edge.cli import app

    built = []
    monkeypatch.setattr(paths, "LIVE_LEDGER", tmp_path / "ledger.json")
    monkeypatch.setattr(recorder, "now_utc", lambda: when)
    monkeypatch.setattr(registry, "load_registry", lambda p: None)
    monkeypatch.setattr(registry, "load_streams", lambda p: None)
    monkeypatch.setattr(ingest, "select_sources", lambda reg, streams, settings: [])
    monkeypatch.setattr(detector, "make_detector", lambda *a, **k: built.append("detector"))
    monkeypatch.setattr(pipeline, "Pipeline", lambda *a, **k: built.append("pipeline"))
    monkeypatch.delenv("EDGE_MQTT_HOST", raising=False)
    result = CliRunner().invoke(app, ["run", *args])
    return result, built


def test_live_run_with_a_budget_refuses_outside_the_window(monkeypatch, tmp_path):
    saturday = datetime(2026, 12, 19, 12, 0, tzinfo=IST)
    result, built = _run_cli(
        monkeypatch, tmp_path, saturday, ["--live", "--budget-id", "presentation-test"]
    )
    assert result.exit_code != 0 and "weekend" in result.output
    assert built == []  # nothing was loaded or contacted
    assert not (tmp_path / "ledger.json").exists()  # and nothing charged


def test_live_run_with_a_spent_budget_refuses(monkeypatch, tmp_path):
    Ledger(tmp_path / "ledger.json", "presentation-test", 120).add({"minutes": 120.0})
    friday_noon = datetime(2026, 12, 18, 12, 0, tzinfo=IST)
    result, built = _run_cli(
        monkeypatch, tmp_path, friday_noon, ["--live", "--budget-id", "presentation-test"]
    )
    assert result.exit_code != 0 and built == []


def test_cached_boxes_are_only_reused_for_the_same_settings(tmp_path):
    from corridor_edge.flow.offline import load_cache

    f = tmp_path / "detections.jsonl"
    f.write_text('{"seq": 1, "weights": "abc@640/0.25", "boxes": [["car", 0.5, [0, 0, 9, 9]]]}\n')
    assert set(load_cache(f, "abc@640/0.25")) == {1}
    assert load_cache(f, "abc@960/0.1") == {}


def test_offline_counting_has_its_own_model_and_the_live_one_stays_small():
    from corridor_edge import paths
    from corridor_edge.ingest.config import LiveSettings

    s = LiveSettings.load(paths.LIVE_CONFIG, {})
    assert s.model.weights == "yolov8n.pt" and s.offline_model.weights == "yolov8m.pt"
    assert s.offline_model.conf <= 0.15  # the tracker's low-confidence stage gets its boxes
