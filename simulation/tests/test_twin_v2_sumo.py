"""SUMO smoke runs of izmir_twin_v2: every committed scenario loads, runs and moves traffic."""

import subprocess
from pathlib import Path

import pytest

SIM = Path(__file__).resolve().parents[1]
SCEN = SIM / "scenarios" / "izmir_twin_v2"
pytestmark = pytest.mark.sumo


@pytest.mark.parametrize(
    "folder", sorted(p.parent for p in SCEN.glob("*/scenario.yaml")), ids=lambda p: p.name
)
def test_scenario_runs_headless(folder, tmp_path):
    from corridor_twin import validate as V

    stats = tmp_path / "stats.xml"
    # seed 2000: the held-out test seeds 1000-1011 belong to the final evaluation alone
    r = subprocess.run(
        ["sumo", "-c", str(folder / f"{folder.name}.sumocfg"), "--seed", "2000", "--end", "300",
         "--statistic-output", str(stats), "--no-step-log", "true"],
        capture_output=True, text=True,
    )  # fmt: skip
    assert r.returncode == 0, r.stderr[-1000:]
    assert "Error" not in r.stderr
    s = V.read_stats(stats)
    assert s["inserted"] > 50, "vehicles enter the network"
    assert s["teleports"] == 0, "no vehicle is stuck in the first five minutes"
