"""shared/contracts/registry/cameras.json is generated from the edge configs and stays in step."""

import importlib.util
import json

from corridor_edge import paths

SCRIPT = paths.EDGE / "scripts" / "export_camera_registry.py"


def _module():
    spec = importlib.util.spec_from_file_location("export_camera_registry", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cameras_json_is_up_to_date(capsys):
    assert _module().main(["--check"]) == 0, capsys.readouterr().out


def test_every_enabled_camera_with_a_position_and_no_urls():
    data = _module().build()
    cams = {c["camera_id"]: c for c in data["cameras"]}
    assert len(cams) >= 60  # the fleet
    tekel = cams["tekel-meydani"]
    assert tekel["intersection"]["id"] == "alsancak_station"
    assert [lane["lane_map_id"] for lane in tekel["lanes"]] == [
        "north_east_2_1",
        "north_east_2_2",
        "north_east_1",
    ]
    assert tekel["roi"]["homography"] is False  # queue_m is an estimate
    assert tekel["sampling"]["mode"] == "stream" and tekel["priority_tier"] == 1
    for cam in cams.values():
        assert cam["sampling"]["mode"] in ("stream", "snapshot")
        assert cam["sampling"]["expected_interval_s"] >= (0.5 if cam is tekel else 60)
        assert cam["priority_tier"] in (1, 2, 3)
        if cam["camera_id"] != "tekel-meydani":
            assert cam["lanes"] == [] or cam["roi"]  # whole-picture counts without an ROI
    text = json.dumps(data)
    assert "http" not in text and "stream_url" not in text
