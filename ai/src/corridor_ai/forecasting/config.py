"""Typed loader for ai/configs/forecasting.yaml (scenario + backtest + IZUM paths)."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from corridor_ai.common.config import _find
from corridor_ai.forecasting.backtest import BacktestConfig
from corridor_ai.forecasting.scenario import DemandProfile, ScenarioConfig


@dataclass(frozen=True)
class ForecastingConfig:
    scenario: ScenarioConfig = field(default_factory=ScenarioConfig)
    backtest: BacktestConfig = field(default_factory=BacktestConfig)
    izum_counts_path: str | None = None  # overridden by the IZUM_COUNTS_PATH env variable
    calibrate_from_izum: bool = True
    out_dir: str = "ai/runs/forecasting"


def _build(cls, data: dict):
    kw = {}
    for f in dataclasses.fields(cls):
        if f.name not in data:
            continue
        v = data[f.name]
        if f.name == "profile":
            v = _build(DemandProfile, v)
        elif isinstance(v, list):
            v = tuple(v)
        kw[f.name] = v
    unknown = set(data) - {f.name for f in dataclasses.fields(cls)}
    if unknown:
        raise ValueError(f"unknown {cls.__name__} keys: {sorted(unknown)}")
    return cls(**kw)


def load_forecasting_config(path: str | Path) -> ForecastingConfig:
    raw = yaml.safe_load(_find(path).read_text("utf-8")) or {}
    return ForecastingConfig(
        scenario=_build(ScenarioConfig, raw.get("scenario", {})),
        backtest=_build(BacktestConfig, raw.get("backtest", {})),
        izum_counts_path=raw.get("izum_counts_path"),
        calibrate_from_izum=bool(raw.get("calibrate_from_izum", True)),
        out_dir=raw.get("out_dir", "ai/runs/forecasting"),
    )
