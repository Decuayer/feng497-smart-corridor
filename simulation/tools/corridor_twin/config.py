"""The twin's build configuration (network/izmir_twin_v1/build_config.yaml).

`TwinConfig` offers the attributes that the reused osm_alsancak_v1 stages
(corridor_ai.netbuild.osm_v1) read from their own config object, with the twin's paths.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from corridor_twin.paths import CONFIG, REPO, SIM_DIR, resolve


@dataclass
class TwinConfig:
    path: Path
    raw: dict[str, Any]
    out_root: Path | None = None  # set by `build --check`: write outputs to a temp copy

    # -------------------------------------------------- attributes osm_v1 reads
    @property
    def fixture_dir(self) -> Path:
        return self.out_root or self.path.parent

    def fx(self, rel: str) -> Path:
        return self.fixture_dir / rel

    @property
    def osm_file(self) -> Path:
        return resolve(self.raw["osm"]["file"], REPO)

    @property
    def work_dir(self) -> Path:
        base = self.out_root or SIM_DIR
        return resolve(self.raw["outputs"]["work_dir"], base)

    @property
    def generated_dir(self) -> Path:
        return self.fx(self.raw["outputs"]["generated_dir"])

    @property
    def net_out(self) -> Path:
        return self.fx(self.raw["outputs"]["net"])

    def patch(self, kind: str) -> Path | None:
        rel = (self.raw.get("patches") or {}).get(kind)
        return (self.path.parent / rel) if rel else None

    # -------------------------------------------------- twin
    @property
    def name(self) -> str:
        return self.path.parent.name

    @property
    def scen_dir(self) -> Path:
        return (self.out_root / "scenarios") if self.out_root else SIM_DIR / "scenarios" / self.name

    @property
    def scenarios(self) -> dict[str, dict[str, Any]]:
        return dict(self.raw["scenarios"]["list"])

    def data_file(self, rel: str) -> Path:
        return resolve(rel, REPO)


def load_config(path: str | Path | None = None, out_root: Path | None = None) -> TwinConfig:
    p = Path(path) if path else CONFIG
    return TwinConfig(p.resolve(), yaml.safe_load(p.read_text("utf-8")), out_root)
