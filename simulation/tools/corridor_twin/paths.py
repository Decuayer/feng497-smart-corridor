"""Stable paths of the twin (repo-relative; nothing depends on the working directory)."""

from __future__ import annotations

from pathlib import Path

SIM_DIR = Path(__file__).resolve().parents[2]
REPO = SIM_DIR.parent
TWIN = "izmir_twin_v1"
NET_DIR = SIM_DIR / "network" / TWIN
SCEN_DIR = SIM_DIR / "scenarios" / TWIN
CONFIG = NET_DIR / "build_config.yaml"
TWINS = ("izmir_twin_v1", "izmir_twin_v2", "izmir_twin_v3")
VALIDATION_DIR = SIM_DIR / "validation"


def twin_config(name: str) -> Path:
    return SIM_DIR / "network" / name / "build_config.yaml"


def resolve(path: str | Path, base: Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else (base / p).resolve()
