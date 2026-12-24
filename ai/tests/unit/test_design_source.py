from corridor_ai.congestion.evaluate import design_source

SPEC = {"design_scenario": {"pm": "pm_peak_100"}, "design_own": ["pm_normal"]}


def test_stress_tests_use_the_period_and_other_traffic_uses_itself():
    assert design_source(SPEC, "pm_peak_110", "pm") == "pm_peak_100"
    assert design_source(SPEC, "pm_normal", "pm") == "pm_normal"
    assert design_source({"design_scenario": {"pm": "x"}}, "pm_normal", "pm") == "x"
