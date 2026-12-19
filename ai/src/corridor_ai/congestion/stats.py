"""Paired comparison of strategies over the same seeds (docs/congestion/evaluation_plan.md).

Every strategy sees the same demand and seed, so the test is on the per-seed differences:
mean difference with a t-based 95 % interval, paired effect size (Cohen's d_z), an exact
sign-flip permutation p-value (no normality needed at n = 10-12), and Holm's correction over the
whole family of comparisons.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats as st


@dataclass(frozen=True)
class Paired:
    n: int
    base_mean: float
    mean: float
    diff: float
    ci_low: float
    ci_high: float
    effect_dz: float
    p: float

    @property
    def diff_pct(self) -> float:
        return 100 * self.diff / self.base_mean if self.base_mean else math.nan

    @property
    def ci_pct(self) -> tuple[float, float]:
        if not self.base_mean:
            return math.nan, math.nan
        return 100 * self.ci_low / self.base_mean, 100 * self.ci_high / self.base_mean


def sign_flip_p(d: np.ndarray, samples: int = 20000, seed: int = 0) -> float:
    """Two-sided permutation p-value of mean(d) = 0; exact up to 15 pairs."""
    d = np.asarray(d, dtype=float)
    if not len(d) or np.allclose(d, 0):
        return 1.0
    obs = abs(d.mean())
    if len(d) <= 15:
        signs = np.array(list(itertools.product((1, -1), repeat=len(d))))
        return float(np.mean(np.abs(signs @ d) / len(d) >= obs - 1e-12))
    signs = np.random.default_rng(seed).choice((1, -1), size=(samples, len(d)))
    return float((1 + np.sum(np.abs(signs @ d) / len(d) >= obs - 1e-12)) / (samples + 1))


def paired(base: dict[int, float], other: dict[int, float]) -> Paired:
    """`base` and `other`: seed -> value. Missing pairs are an error, never dropped silently."""
    if set(base) != set(other):
        raise ValueError(f"unpaired seeds: {sorted(set(base) ^ set(other))}")
    seeds = sorted(base)
    b, o = np.array([base[s] for s in seeds], float), np.array([other[s] for s in seeds], float)
    d = o - b
    n = len(d)
    sd = float(d.std(ddof=1)) if n > 1 else math.nan
    half = float(st.t.ppf(0.975, n - 1)) * sd / math.sqrt(n) if n > 1 else math.nan
    m = float(d.mean())
    dz = m / sd if sd else (0.0 if m == 0 else math.copysign(math.inf, m))
    return Paired(n, float(b.mean()), float(o.mean()), m, m - half, m + half, dz, sign_flip_p(d))


def holm(ps: list[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values, in the given order."""
    order = sorted(range(len(ps)), key=ps.__getitem__)
    out, worst = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        worst = max(worst, min(1.0, (len(ps) - rank) * ps[i]))
        out[i] = worst
    return out


def value(row: dict[str, Any], path: str) -> float:
    """`routes.konak_to_alsancak.mean_s` -> the number in a run row."""
    cur: Any = row
    for k in path.split("."):
        cur = cur[k]
    return math.nan if cur is None else float(cur)


def by_seed(rows: list[dict[str, Any]], scenario: str, strategy: str, kpi: str) -> dict[int, float]:
    out: dict[int, float] = {}
    for r in rows:
        if r["scenario"] == scenario and r["strategy"] == strategy:
            if "error" in r:
                raise ValueError(
                    f"failed run: {scenario} {strategy} seed {r['seed']}: {r['error']}"
                )
            if r["seed"] in out:
                raise ValueError(f"duplicate run: {scenario} {strategy} seed {r['seed']}")
            out[r["seed"]] = value(r, kpi)
    return out


def compare(rows: list[dict[str, Any]], scenarios: list[str], strategies: list[str],
            baselines: list[str], kpi: str) -> list[dict[str, Any]]:  # fmt: skip
    """All strategy x scenario x baseline comparisons of one KPI, Holm-adjusted together."""
    out = []
    for sc in scenarios:
        for base in baselines:
            ref = by_seed(rows, sc, base, kpi)
            for s in strategies:
                if s == base:
                    continue
                p = paired(ref, by_seed(rows, sc, s, kpi))
                out.append({"scenario": sc, "strategy": s, "baseline": base, "kpi": kpi,
                            "n": p.n, "base_mean": p.base_mean, "mean": p.mean, "diff": p.diff,
                            "diff_pct": p.diff_pct, "ci": [p.ci_low, p.ci_high],
                            "ci_pct": list(p.ci_pct), "effect_dz": p.effect_dz,
                            "p": p.p})  # fmt: skip
    for row, q in zip(out, holm([r["p"] for r in out]), strict=True):
        row["p_holm"] = q
        row["significant"] = q < 0.05
    return out
