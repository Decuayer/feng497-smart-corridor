"""The committed izmir_twin_v2: network facts, signal limits and scenario files (sumolib only)."""

import gzip
import json
from functools import lru_cache
from pathlib import Path

import pytest
import yaml

SIM = Path(__file__).resolve().parents[1]
NET_DIR = SIM / "network" / "izmir_twin_v2"
SCEN = SIM / "scenarios" / "izmir_twin_v2"
REG = SIM.parent / "shared" / "contracts" / "registry"
PILOTS = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"]


@lru_cache(maxsize=1)
def net():
    sumolib = pytest.importorskip("sumolib")
    return sumolib.net.readNet(str(NET_DIR / "twin.net.xml.gz"), withPrograms=True)


def folders():
    return sorted(p for p in SCEN.iterdir() if (p / "scenario.yaml").exists())


def test_the_brief_scenarios_exist():
    want = {"am_peak_100", "pm_peak_100", "pm_peak_110", "pm_peak_120", "pm_incident",
            "event_kordon", "offpeak"}  # fmt: skip
    assert want <= {p.name for p in folders()}


@pytest.mark.parametrize("folder", folders(), ids=lambda p: p.name)
def test_scenario_is_complete_and_described(folder):
    meta = yaml.safe_load((folder / "scenario.yaml").read_text("utf-8"))
    cfg = (folder / f"{folder.name}.sumocfg").read_text("utf-8")
    assert len(meta["description"]) > 20 and "\n" not in meta["description"].strip()
    assert meta["observed_scale"] == 1.0 and meta["time_to_teleport_s"] == 600
    assert meta["end_s"] == meta["warmup_s"] + meta["measure_s"] + meta["cooldown_s"]
    for f in meta["route_files"]:
        assert (folder / f).exists() and f in cfg
        opener = gzip.open if f.endswith(".gz") else open
        with opener(folder / f, "rb") as fh:
            assert b"<routes" in fh.read(4000)


def test_pilots_keep_their_contract_ids():
    assert set(PILOTS) <= {t.getID() for t in net().getTrafficLights()}


def test_programs_respect_the_signal_limits():
    for t in net().getTrafficLights():
        for prog in t.getPrograms().values():
            ph = prog.getPhases()
            for k, p in enumerate(ph):
                if any(c in "yY" for c in p.state):
                    assert p.duration == 3
                    after = ph[(k + 1) % len(ph)]
                    assert set(after.state) <= set("rs") and after.duration == 1
                elif any(c in "Gg" for c in p.state) and len(ph) > 1:
                    assert 10 <= p.duration <= 60


def test_documented_fixes_are_in_the_network():
    n = net()
    assert n.getNode("2084965031").getType() == "zipper"  # F16, Gaziler
    e = n.getEdge("739763301#7")  # F15, Fevzi Pasa stop line
    used = {c.getFromLane().getIndex() for cs in e.getOutgoing().values() for c in cs}
    assert used == {0, 1, 2, 3}


def test_every_fix_is_documented():
    text = (NET_DIR / "FIXES.md").read_text("utf-8")
    for k in range(1, 17):
        assert f"| F{k:02d} |" in text


# ---- the contract registry describes this twin (moved from the v1 tests) ----
def test_lane_map_matches_the_twin_and_names_are_clear():
    lanes = json.loads((REG / "lane_map.json").read_text("utf-8"))
    assert lanes["fixture"] == "simulation/network/izmir_twin_v2"
    for items in lanes["intersections"].values():
        for lid, item in items.items():
            lane = net().getLane(item["sumo_lane_id"])
            assert lane.getEdge().getName() == item["street"] or item["street"] == "(unnamed)"
            assert lid.startswith(item["approach"] + "_")
    ast = lanes["intersections"]["alsancak_station"]
    assert ast["north_east_1"]["sumo_lane_id"] == "1304275014_0"  # Talatpaşa kerb lane
    assert ast["north_east_2"]["sumo_lane_id"] == "1304275014_1"  # Talatpaşa median lane
    assert ast["north_east_2_1"]["sumo_lane_id"] == "634192220_0"  # slip road


def test_phase_plans_are_the_twins_programs():
    plans = json.loads((REG / "phase_plans.json").read_text("utf-8"))["plans"]
    for cid in PILOTS:
        prog = next(iter(net().getTLS(cid).getPrograms().values()))
        greens = [p.duration for p in prog.getPhases()
                  if any(c in "Gg" for c in p.state) and "y" not in p.state.lower()]  # fmt: skip
        assert [p["default_green_s"] for p in plans[cid]["phases"]] == greens
