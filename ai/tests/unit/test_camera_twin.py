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


def test_counted_minutes_have_streets_and_no_half_watched_minute():
    s = next(x for x in C.build()["sessions"] if x["scenario"].endswith("20261218_midday"))
    assert s["edges"]["1304275014"]["street"] == "Talatpaşa Bulvarı"
    assert len(s["minutes"]) >= 8
    assert s["minutes"][0]["time"] == "12:01"  # 12:00 was watched for 11 s only
    # the same vehicles as in the calibration: two lanes of Talatpaşa are one entry
    total = sum(m["edges"]["1304275014"]["vehicles"] for m in s["minutes"])
    assert 60 <= total <= 67  # 67 in the whole session


def test_a_scenario_without_published_minutes_still_works(tmp_path):
    assert C.minutes({"session": "none"}, tmp_path) == []
