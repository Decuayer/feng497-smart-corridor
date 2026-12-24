from corridor_twin.variants import normal_evening


def test_normal_evening_scales_the_morning_and_keeps_the_input():
    t = {"points": {"p": {"edge": "e", "vph": {"am": 1000.0, "pm": 1140.0, "off_peak": 430.0}}}}
    out = normal_evening(t, 0.851)
    assert out["points"]["p"]["vph"] == {"am": 1000.0, "pm": 851.0, "off_peak": 430.0}
    assert t["points"]["p"]["vph"]["pm"] == 1140.0
