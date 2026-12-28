"""The committed twin: network facts, contract consistency, scenario files (sumolib only)."""

from functools import lru_cache
from pathlib import Path

import pytest
import yaml

SIM = Path(__file__).resolve().parents[1]
NET_DIR = SIM / "network" / "izmir_twin_v1"
SCEN = SIM / "scenarios" / "izmir_twin_v1"
PILOTS = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"]


@lru_cache(maxsize=1)
def net():
    sumolib = pytest.importorskip("sumolib")
    return sumolib.net.readNet(str(NET_DIR / "twin.net.xml.gz"), withPrograms=True)


def test_pilot_lights_exist_with_contract_ids():
    ids = {t.getID() for t in net().getTrafficLights()}
    assert set(PILOTS) <= ids


def test_registry_lights_are_in_the_twin():
    reg = yaml.safe_load((SIM.parent / "shared/contracts/intersections.yaml").read_text("utf-8"))
    ids = {t.getID() for t in net().getTrafficLights()}
    for e in reg["intersections"] + reg["network_lights"]:
        assert e["prototype_fixture_v1"]["tls_id"] in ids, e["id"]


def test_camera_approaches_have_the_lanes_the_camera_shows():
    cfg = yaml.safe_load((NET_DIR / "build_config.yaml").read_text("utf-8"))
    for spec in cfg["camera_approaches"].values():
        for edge, lanes in spec["edges"].items():
            assert net().getEdge(edge).getLaneNumber() == lanes


def test_talatpasa_median_lane_does_not_turn_into_ziya_gokalp():
    n = net()
    tp, zg = n.getEdge("1304275014"), n.getEdge("566316435#0")
    assert zg not in tp.getOutgoing()
    assert zg in n.getEdge("634192220").getOutgoing()  # the slip road carries that movement
    assert n.getEdge("634192220").getName() == "Ziya Gökalp Blv. link"


def test_programs_respect_the_signal_limits():
    for t in net().getTrafficLights():
        for prog in t.getPrograms().values():
            ph = prog.getPhases()
            for k, p in enumerate(ph):
                if any(c in "yY" for c in p.state):
                    assert p.duration == 3
                    assert set(ph[(k + 1) % len(ph)].state) <= set("rs")
                    assert ph[(k + 1) % len(ph)].duration == 1
                elif any(c in "Gg" for c in p.state) and len(ph) > 1:
                    assert 10 <= p.duration <= 60


@pytest.mark.parametrize("name", ["base", "am_peak", "pm_peak", "incident_sair_esref", "emergency"])
def test_scenario_files(name):
    d = SCEN / name
    meta = yaml.safe_load((d / "scenario.yaml").read_text("utf-8"))
    cfg = (d / f"{name}.sumocfg").read_text("utf-8")
    for f in meta["route_files"]:
        assert (d / f).exists() and f in cfg
    assert (d / "../../../network/izmir_twin_v1/twin.net.xml.gz").resolve().exists()
    assert meta["end_s"] == meta["warmup_s"] + meta["measure_s"]


def test_corridor_routes_pass_the_six_pilots_in_order():
    c = yaml.safe_load((NET_DIR / "corridor.yaml").read_text("utf-8"))
    assert c["routes"]["alsancak_to_konak"]["agents_in_order"] == PILOTS
    assert c["routes"]["konak_to_alsancak"]["agents_in_order"] == PILOTS[::-1]
