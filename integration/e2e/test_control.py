"""Runtime control through the broker (ADR 0009): REST -> backend -> MQTT ai/control -> ai-bridge
-> ai/status. Every command acts on the SIMULATION; a controller switch waits for a phase
boundary, and the lights keep passing the phase machine and the backend's gateway."""

import urllib.error

import pytest
from conftest import Api, wait_for


def control(api, **body):
    answer = api.post("/ai/control", body)  # the backend gives the command its id
    assert answer["published"] is True
    return answer["command_id"]


def answered(api, command_id):
    """The bridge's answer to one command, from GET /ai/runtime."""
    rt = api.get("/ai/runtime") or {}
    last = rt.get("last_command") or {}
    return rt if last.get("command_id") == command_id else None


def test_controller_switch_reaches_the_simulation(api):
    wait_for(lambda: api.get("/ai/runtime"), 60, "the bridge's first runtime report")
    try:
        cid = control(api, command="set_controller", controller="webster")
        rt = wait_for(lambda: answered(api, cid), 30, "the bridge's answer to set_controller")
        assert rt["last_command"]["result"] in ("applied", "pending")
        # a phase lasts at most 60 s + 3 s yellow + 1 s all-red (simulated, speed >= 1)
        wait_for(lambda: api.get("/ai/runtime")["controller"] == "webster", 90, "the switch")
        assert api.get("/ai/runtime").get("controller_pending") in (None, "webster")
    finally:
        control(api, command="set_controller", controller="max_pressure")


def test_strategy_switch_with_the_spillback_guard(api):
    try:
        cid = control(api, command="set_controller", controller="actuated", guard=True)
        rt = wait_for(lambda: answered(api, cid), 30, "the answer to the strategy switch")
        assert rt["last_command"]["result"] in ("applied", "pending"), rt["last_command"]
        rt = wait_for(
            lambda: (r := api.get("/ai/runtime"))["controller"] == "actuated" and r,
            90,
            "the switch",
        )
        assert rt["guard"] is True
    finally:
        control(api, command="set_controller", controller="max_pressure", guard=False)


def live(api):
    """The newest live metrics of the simulation; empty before the first report."""
    return api.get("/ai/metrics")["latest"] or {}


# Talatpasa Blv. towards Alsancak station (shared/contracts/registry/lane_map.json)
LINK = "1304275014"


def test_incident_appears_in_the_live_metrics_and_can_be_cleared(api):
    cid = control(api, command="inject_incident", link_id=LINK, lane=0, duration_s=600)
    try:
        rt = wait_for(lambda: answered(api, cid), 30, "the answer to inject_incident")
        assert rt["last_command"]["result"] == "applied", rt["last_command"]
        incident = wait_for(lambda: live(api).get("incident"), 60, "the incident in the metrics")
        assert (incident["link_id"], incident["lane"]) == (LINK, 0)
        assert 0 < incident["remaining_s"] <= 600
    finally:
        control(api, command="clear_incident")
    wait_for(lambda: live(api) and live(api)["incident"] is None, 60, "the cleared incident")


def test_an_incident_on_an_unknown_street_is_refused_by_the_simulation(api):
    cid = control(api, command="inject_incident", link_id="no_such_street", lane=0, duration_s=60)
    rt = wait_for(lambda: answered(api, cid), 30, "the answer to a wrong incident")
    assert rt["last_command"]["result"] == "rejected", rt["last_command"]


def test_demand_and_shadow_baseline_reach_the_simulation(api):
    try:
        control(api, command="set_demand", demand_pct=80)
        wait_for(lambda: api.get("/ai/runtime").get("demand_pct") == 80, 30, "80 % demand")
        control(api, command="set_shadow", enabled=True)
        # the shadow run first catches up with the live run
        shadow = wait_for(lambda: live(api).get("shadow"), 240, "the shadow baseline")
        assert shadow["vehicles"] >= 0 and shadow["total_delay_veh_h"] >= 0
    finally:
        control(api, command="set_shadow", enabled=False)
        control(api, command="set_demand", demand_pct=100)


def test_dispatched_ambulance_gets_the_green_wave(api):
    before = {e["event_id"] for e in api.get("/logs?event_type=preemption_started&limit=1000")}
    cid = control(api, command="dispatch_emergency", route_id="corridor", vehicle_type="ambulance")
    rt = wait_for(lambda: answered(api, cid), 30, "the bridge's answer to dispatch_emergency")
    assert rt["last_command"]["result"] == "applied", rt["last_command"]
    wait_for(
        lambda: {e["event_id"] for e in api.get("/logs?event_type=preemption_started&limit=1000")}
        - before,
        240,
        "a pre-clear for the dispatched ambulance",
    )


def test_unknown_controller_and_viewer_are_refused(env, api):
    with pytest.raises(urllib.error.HTTPError) as bad:
        api.post("/ai/control", {"command": "set_controller", "controller": "skynet"})
    assert bad.value.code == 422
    viewer = Api(env, role="viewer")
    with pytest.raises(urllib.error.HTTPError) as refused:
        viewer.post("/ai/control", {"command": "set_speed", "speed": 2})
    assert refused.value.code == 403
