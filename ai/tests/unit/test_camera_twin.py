"""Dashboard data of the camera-calibrated scenarios (no SUMO, no pictures)."""

import json

from corridor_ai.reporting import camera_twin as C


def test_real_calibration_files_give_counts_and_twin_flows():
    res = C.build()
    assert res["sessions"], "the midday session is in the repository"
    for s in res["sessions"]:
        assert set(s["edges"]) == {"1304275014", "634192220"}
        assert all(v["counted_vph"] > 0 for v in s["edges"].values())
    text = json.dumps(res)
    assert "http" not in text and ".jpg" not in text


def test_without_a_hand_count_the_accuracy_is_unknown_not_perfect(tmp_path):
    assert C.build(accuracy=tmp_path / "none.json")["accuracy"] is None
