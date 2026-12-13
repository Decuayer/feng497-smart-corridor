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


def test_only_enabled_and_verified_or_mapped_cameras_without_urls():
    data = _module().build()
    ids = [c["camera_id"] for c in data["cameras"]]
    assert ids == ["tekel-meydani"]  # today: the only verified camera with lanes
    cam = data["cameras"][0]
    assert cam["intersection"]["id"] == "alsancak_station"
    assert [lane["lane_map_id"] for lane in cam["lanes"]] == [
        "north_east_2_1",
        "north_east_2_2",
        "north_east_1",
    ]
    assert cam["roi"]["homography"] is False  # queue_m is an estimate
    text = json.dumps(data)
    assert "http" not in text and "stream_url" not in text
