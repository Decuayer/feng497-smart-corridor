"""SUMO tests: reproducible build, scenario smoke runs, the TraCI layer."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SIM = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.sumo


@pytest.mark.skipif(
    not os.environ.get("TWIN_BUILD_CHECK"), reason="set TWIN_BUILD_CHECK=1 (~1 min)"
)
def test_build_is_reproducible():
    env = {**os.environ, "PYTHONPATH": str(SIM / "tools")}
    r = subprocess.run([sys.executable, "-m", "corridor_twin", "build", "--check"], cwd=SIM,
                       env=env, capture_output=True, text=True)  # fmt: skip
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


@pytest.mark.parametrize("name", ["base", "am_peak", "pm_peak", "incident_sair_esref", "emergency"])
def test_scenario_runs_headless(name):
    cfg = SIM / "scenarios" / "izmir_twin_v1" / name / f"{name}.sumocfg"
    r = subprocess.run(["sumo", "-c", str(cfg), "--seed", "1000", "--end", "300"],
                       capture_output=True, text=True)  # fmt: skip
    assert r.returncode == 0, r.stderr[-1000:]
    assert "Error" not in r.stderr


def test_traci_layer_drives_a_light_only_through_the_safety_layer():
    from twin_traci import TwinSim

    with TwinSim("base", seed=1000) as sim:
        assert not hasattr(sim, "set_phase")
        ctl = sim.control("alsancak_station")
        states = []
        for t in range(90):
            ctl.request(1 if t >= 20 else 0)
            sim.step()
            states.append(sim.signal("alsancak_station").state)
        info = sim.signal("alsancak_station")
        assert info.controlled and info.green_phase in (0, 1)
        assert any("y" in s for s in states)  # the switch went through yellow
        m = sim.lane_metrics(["1304275014_0"])["1304275014_0"]
        assert m.queue_veh >= 0 and m.queue_m >= 0 and 0 <= m.occupancy_pct <= 100
