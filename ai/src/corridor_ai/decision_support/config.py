"""Typed loader for ai/configs/llm.yaml, with .env overrides for the provider.

Environment variables (see .env.example) override the file:
``LLM_PROVIDER``, ``LLM_MODEL``, ``OLLAMA_BASE_URL``, ``LLM_API_BASE``, ``LLM_API_KEY``.
The API key is only ever read from the environment, never from the YAML file.
"""

from __future__ import annotations

import dataclasses
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from corridor_ai.common.config import _find
from corridor_ai.decision_support.synthetic_logs import SyntheticLogConfig

PROVIDERS = ("template", "ollama", "openai_compatible")


@dataclass(frozen=True)
class LLMConfig:
    provider: str = "ollama"
    model: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    api_base: str | None = None  # openai_compatible only; no default, so nothing leaves the Mac
    temperature: float = 0.0
    seed: int = 0
    max_retries: int = 1
    timeout_s: float = 180.0
    num_ctx: int = 8192
    max_alerts: int = 12
    json_mode: bool = True
    think: bool | None = False  # Ollama "think" flag for reasoning models; None = not sent
    out_dir: str = "ai/runs/decision_support"
    synthetic: SyntheticLogConfig = field(default_factory=SyntheticLogConfig)

    @property
    def api_key(self) -> str | None:
        return os.environ.get("LLM_API_KEY") or None


def _build(cls, data: dict):
    names = {f.name for f in dataclasses.fields(cls)}
    unknown = set(data) - names
    if unknown:
        raise ValueError(f"unknown {cls.__name__} keys: {sorted(unknown)}")
    kw = {}
    for k, v in data.items():
        if k == "synthetic":
            v = _build(SyntheticLogConfig, v or {})
        elif isinstance(v, list):
            v = tuple(v)
        kw[k] = v
    return cls(**kw)


def load_llm_config(path: str | Path = "ai/configs/llm.yaml", env: bool = True) -> LLMConfig:
    data = yaml.safe_load(_find(path).read_text("utf-8")) or {}
    if "api_key" in data:
        raise ValueError("never put api_key in a config file; use LLM_API_KEY in .env")
    cfg = _build(LLMConfig, data)
    if env:
        over = {
            "provider": os.environ.get("LLM_PROVIDER"),
            "model": os.environ.get("LLM_MODEL"),
            "ollama_base_url": os.environ.get("OLLAMA_BASE_URL"),
            "api_base": os.environ.get("LLM_API_BASE"),
        }
        cfg = dataclasses.replace(cfg, **{k: v for k, v in over.items() if v})
    if cfg.provider not in PROVIDERS:
        raise ValueError(f"LLM provider must be one of {PROVIDERS}, got '{cfg.provider}'")
    return cfg
