import asyncio
import json
from datetime import date

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from corridor_edge import cli, paths
from corridor_edge.detect.detector import Detection
from corridor_edge.roi import tool
from corridor_edge.roi.models import Homography, Lane, Roi, load_rois
from corridor_edge.roi.queue import LaneEstimator, QueueSettings, iou
from corridor_edge.telemetry.messages import validate

# An L-shaped (concave) lane and a plain one, drawn on a 1600 x 960 picture.
L_SHAPE = [(0, 0), (800, 0), (800, 400), (400, 400), (400, 960), (0, 960)]
RIGHT = [(1000, 0), (1600, 0), (1600, 960), (1000, 960)]


def roi(**extra) -> Roi:
    return Roi(
        camera_id="tekel-meydani",
        image_size=(1600, 960),
        drawn_on="synthetic",
        drawn_by="test",
        drawn_at=date(2026, 12, 11),
        lanes=[Lane(id="L1", polygon=L_SHAPE), Lane(id="north_1", approach="north", polygon=RIGHT)],
        **extra,
    )


def car(x: float, y_bottom: float, cls: str = "car") -> Detection:
    return Detection(cls, 0.9, (x - 20, y_bottom - 30, x + 20, y_bottom))


def test_lanes_by_bottom_centre_on_a_smaller_picture():
    lanes = LaneEstimator(roi(), QueueSettings())
    # 800 x 480 picture = half size: L1 inner corner at (200, 200)
    found = [car(100, 100), car(100, 400), car(300, 400), car(600, 300), car(450, 100)]
    out = lanes.estimate(found, 800, 480, at=0.0)
    assert [(lane["id"], lane["count"]) for lane in out] == [("L1", 2), ("north_1", 1)]
    assert out[1]["approach"] == "north" and out[0]["approach"] == "TBD"
    assert lanes.lane_of(car(300, 400)) is None  # in the notch of the L


def test_stopped_vehicles_and_queue_without_homography():
    lanes = LaneEstimator(roi(), QueueSettings(max_gap_s=3))
    first = [car(100, 100), car(100, 300), car(100, 450, "bus")]
    out = lanes.estimate(first, 800, 480, at=0.0)[0]  # nothing to compare yet: unknown, not 0
    assert (out["count"], out["stopped"], out["queue_m"]) == (3, None, None)
    second = [car(101, 100), car(100, 340), car(100, 450)]  # still, moved, other class
    l1, _ = lanes.estimate(second, 800, 480, at=0.5)
    assert (l1["count"], l1["stopped"], l1["queue_m"]) == (3, 1, 7.5)
    assert l1["queue_method"] == "count_x_spacing"
    assert l1["by_class"] == {"car": 3}
    late, _ = lanes.estimate(second, 800, 480, at=10.0)  # previous picture too old
    assert (late["stopped"], late["queue_m"]) == (None, None)


def test_queue_with_homography_is_the_distance_from_the_stop_line():
    # The picture shows a 20 m x 60 m rectangle of road; the stop line is its bottom edge.
    h = Homography(
        image=[(0, 0), (1600, 0), (1600, 960), (0, 960)],
        ground_m=[(0, 60), (20, 60), (20, 0), (0, 0)],
    )
    lanes = LaneEstimator(roi(homography=h, stop_line=[(0, 960), (1600, 960)]), QueueSettings())
    queue = [car(100, 470), car(100, 240)]  # bottom centres at 1 % and 50 % of the height
    lanes.estimate(queue, 800, 480, at=0.0)
    l1, _ = lanes.estimate(queue, 800, 480, at=0.5)
    assert l1["queue_method"] == "homography"
    assert l1["queue_m"] == pytest.approx(30, abs=0.1)


def test_iou():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1
    assert iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(1 / 3)
    assert iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0


def test_roi_files(tmp_path):
    roi().save(tmp_path / "tekel-meydani.yaml")
    assert load_rois(tmp_path)["tekel-meydani"] == roi()
    (tmp_path / "2-kordon.yaml").write_text((tmp_path / "tekel-meydani.yaml").read_text())
    with pytest.raises(ValueError, match="camera_id is tekel-meydani"):
        load_rois(tmp_path)
    with pytest.raises(ValueError, match="unique"):
        Roi(**{**roi().model_dump(), "lanes": [Lane(id="L1", polygon=RIGHT)] * 2})
    assert load_rois(paths.ROI) is not None  # committed files are valid


def test_editor():
    e = tool.Editor()
    assert e.key("\r") is None and "at least one lane" in e.message
    for x, y in [(0, 0), (10, 0), (10, 10)]:
        e.click(x, y)
    e.click(0, 10)
    e.key("u")
    e.key("n")
    e.click(50, 50)
    e.key("n")  # a lane needs 3 points: kept as current
    assert len(e.lanes) == 1 and e.current == [(50, 50)]
    e.key("s")
    e.click(0, 100)
    e.click(100, 100)
    assert e.stop_line == [(0, 100), (100, 100)] and e.mode == tool.LANE
    e.key("h")
    e.click(1, 1)
    assert e.key("w") is None and "homography" in e.message  # unfinished
    for p in [(2, 2), (3, 3), (4, 4)]:
        e.click(*p)
    assert e.key("\r") == "save"
    assert e.lanes == [[(0, 0), (10, 0), (10, 10)]] and len(e.homography) == 4
    assert e.draw(np.zeros((120, 120, 3), np.uint8)).shape == (120, 120, 3)
    assert tool.Editor().key("\x1b") == "quit"


def test_roi_tool_command(tmp_path, monkeypatch):
    picture = tmp_path / "day.png"
    cv2.imwrite(str(picture), np.zeros((960, 1600, 3), np.uint8))
    drawn = tool.Editor(lanes=[L_SHAPE, RIGHT], stop_line=[(0, 960), (1600, 960)])
    monkeypatch.setattr(tool, "edit", lambda image, title: drawn)
    monkeypatch.setattr(paths, "ROI", tmp_path / "roi")
    result = CliRunner().invoke(
        cli.app,
        ["roi-tool", "tekel-meydani", "--image", str(picture), "--drawn-on", "test picture"],
        input="north-east\nnorth_east\n\nstraight\nGazi Bulvari\n\n\nsideways\n\n\n\n\n",
    )
    assert result.exit_code == 0, result.output
    saved = Roi.load(tmp_path / "roi" / "tekel-meydani.yaml")
    assert saved.image_size == (1600, 960)
    first, second = saved.lanes
    assert (first.id, first.approach, first.direction) == ("north_east_1", "north_east", "straight")
    assert first.description == "Gazi Bulvari"
    assert (second.id, second.approach, second.direction) == ("L2", "TBD", "TBD")
    assert "not a compass approach" in result.output and "direction" in result.output
    assert "right click" in result.output  # the controls are printed
    assert "north_east_1 is the kerb lane of north_east" in result.output
    # north_east_1 is in lane_map.json for alsancak_station, L2 is not
    assert "! north_east_1 is not" not in result.output
    assert "! L2 is not in lane_map.json" in result.output
    rendered = CliRunner().invoke(cli.app, ["roi-render", "tekel-meydani", "--image", str(picture)])
    assert rendered.exit_code == 0, rendered.output
    png = cv2.imread(str(tmp_path / "day_roi.png"))
    assert png.shape == (960, 1600, 3) and png.any()
    assert saved.homography is None and saved.stop_line is not None
    bad = CliRunner().invoke(
        cli.app, ["roi-tool", "nope", "--image", str(picture), "--drawn-on", "x"]
    )
    assert bad.exit_code == 1


async def test_lanes_reach_the_telemetry(server, tmp_path):
    from test_pipeline import run_pipeline

    # Fake pictures are 320 x 240; the stub's first car sits at the left, 140 px down.
    lanes = roi().model_copy(update={"image_size": (320, 240), "lanes": [
        Lane(id="L1", polygon=[(0, 100), (150, 100), (150, 200), (0, 200)])]})  # fmt: skip
    pipeline, lines = await run_pipeline(
        server, "normal", tmp_path, 1.5, rois={"tekel-meydani": lanes}
    )
    observations = [m for m in lines if m["type"] == "camera_observation"]
    for message in observations:
        validate(message)
    first, *rest = [m["payload"]["lanes"][0] for m in observations]
    assert first["count"] >= 1 and first["stopped"] is None  # null: nothing to compare yet
    assert max(lane["stopped"] for lane in rest) >= 1
    assert all(lane["queue_m"] == lane["stopped"] * 7.5 for lane in rest)
    assert json.dumps(lines).count('"lanes": []') == 0
    await asyncio.sleep(0)


def test_kerb_lanes_and_lane_warnings():
    from corridor_edge.roi.models import Lane, kerb_lane_ids, lane_warnings

    lanes = [
        Lane(id="south_west_1", approach="south_west", polygon=L_SHAPE),
        Lane(id="south_west_2", approach="south_west", polygon=L_SHAPE),
        Lane(id="TBD", approach="south_west_2", polygon=L_SHAPE),
        Lane(id="north_east_2_1", approach="north_east_2", polygon=L_SHAPE),
    ]
    assert kerb_lane_ids(lanes) == {"south_west_1", "north_east_2_1"}
    warnings = lane_warnings(lanes, ["south_west_1", "south_west_2", "north_east_2_1"])
    assert len(warnings) == 2
    assert warnings[0].startswith("lane id TBD is not in lane_map.json")
    assert (
        warnings[1] == "approach south_west_2: no lane south_west_2_1, so the kerb lane is unknown"
    )
    assert lane_warnings(lanes[:2], []) == []  # no lane map for this intersection: no id check


def test_saved_tekel_roi_matches_the_lane_map():
    import json

    roi = Roi.load(paths.ROI / "tekel-meydani.yaml")
    known = json.loads((paths.REPO / "shared/contracts/registry/lane_map.json").read_text())[
        "intersections"
    ]["alsancak_station"]
    by_id = {lane.id: lane for lane in roi.lanes}
    assert set(by_id) <= set(known)  # every lane maps to a SUMO lane
    for lane_id, lane in by_id.items():
        assert known[lane_id]["approach"] == lane.approach
    assert known["north_east_1"]["sumo_lane_id"] == "634192220_0"  # the link to Ziya Gokalp
    assert by_id["north_east_1"].direction == "left"
    assert roi.stop_line is not None
