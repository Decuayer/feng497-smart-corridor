"""The published numbers of a session: no picture, address or single vehicle."""

import json

from corridor_edge.flow.publish import published


def test_only_minute_sums_are_published(tmp_path):
    lane = {
        "id": "north_east_1",
        "inbound": 7,
        "outbound": 1,
        "inbound_by_class": {"car": 7},
        "mean_queue_m": 2.34,
    }
    row = {
        "camera_id": "tekel-meydani",
        "bin_start": "2026-12-18T09:01:00Z",
        "bin_s": 60,
        "coverage": 1.0,
        "lanes": [lane],
    }
    (tmp_path / "flows_1min.jsonl").write_text(json.dumps(row) + "\n")
    out = published(tmp_path)
    assert out["bins"] == [
        {
            "start_local": "2026-12-18T12:01+03:00",
            "coverage": 1.0,
            "lanes": {"north_east_1": {"inbound": 7, "mean_queue_m": 2.3}},
        }
    ]
    assert "http" not in json.dumps(out)
