"""Stable paths of the twin (repo-relative; nothing depends on the working directory)."""

from __future__ import annotations

from pathlib import Path

SIM_DIR = Path(__file__).resolve().parents[2]
REPO = SIM_DIR.parent
TWIN = "izmir_twin_v1"
NET_DIR = SIM_DIR / "network" / TWIN
SCEN_DIR = SIM_DIR / "scenarios" / TWIN
CONFIG = NET_DIR / "build_config.yaml"
# a twin is a folder with a build configuration (docs/adding_a_pilot_area.md)
TWINS = tuple(sorted(p.parent.name for p in SIM_DIR.glob("network/izmir_*/build_config.yaml")))
VALIDATION_DIR = SIM_DIR / "validation"


def twin_config(name: str) -> Path:
    return SIM_DIR / "network" / name / "build_config.yaml"


def resolve(path: str | Path, base: Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else (base / p).resolve()
