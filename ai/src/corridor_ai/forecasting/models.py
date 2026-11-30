"""15-min-ahead density forecasters (direct h-step, 5-min bins).

Every model maps the history ``Y[: t + 1]`` (time x detector) to a forecast of
``Y[t + h]`` for each detector. ``predict(Y, origins)`` returns one row per
origin and uses only data up to and including that origin (no leakage).

* ``naive``           y[t]
* ``snaive_day``      y[t + h - 288]   (same 5-min slot yesterday)
* ``snaive_week``     y[t + h - 2016]  (same slot one week ago)
* ``ets``             additive Holt-Winters ETS(A,N,A), daily season m = 288.
  The smoothing parameters are chosen per detector by grid search on the fit
  window's h-step MAE. Own numpy recursion, so forecasts at every origin come
  from one pass.
* ``gbm``             pooled HistGradientBoostingRegressor (scikit-learn). Features:
  own lags, rolling means, seasonal lags, time of day / day of week, the
  detector id, and the upstream/downstream neighbour lags on the corridor.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

BINS_PER_DAY = 288


class Forecaster:
    name = "base"
    min_history = 1

    def fit(self, Y: np.ndarray, fit_end: int, ctx: dict) -> None:  # noqa: B027
        """Fit on Y[:fit_end] (rows before the first test origin)."""

    def predict(self, Y: np.ndarray, origins: np.ndarray, ctx: dict) -> np.ndarray:
        raise NotImplementedError


class Naive(Forecaster):
    name = "naive"

    def __init__(self, h: int) -> None:
        self.h = h

    def predict(self, Y, origins, ctx):
        return Y[origins]


class SeasonalNaive(Forecaster):
    def __init__(self, h: int, period: int, name: str) -> None:
        self.h, self.period, self.name = h, period, name
        self.min_history = period

    def predict(self, Y, origins, ctx):
        idx = origins + self.h - self.period
        if (idx < 0).any():
            raise ValueError(f"{self.name}: not enough history")
        return Y[idx]


# ------------------------------------------------------------------- ETS
def holt_winters_path(Y: np.ndarray, alpha: np.ndarray, gamma: np.ndarray, m: int, h: int):
    """ETS(A,N,A) recursion, vectorised over detectors.

    Returns F with F[t] = forecast of Y[t + h] made at origin t (NaN for t < m).
    Initialisation from the first season: level = its mean, seasonals = deviations.
    """
    T, n = Y.shape
    F = np.full((T, n), np.nan)
    level = Y[:m].mean(axis=0)
    season = (Y[:m] - level).copy()  # ring buffer, season[k % m] = s_k
    for t in range(m, T):
        s_old = season[t % m]
        y = Y[t]
        new_level = alpha * (y - s_old) + (1 - alpha) * level
        season[t % m] = gamma * (y - level) + (1 - gamma) * s_old
        level = new_level
        if h <= m:
            F[t] = level + season[(t + h) % m]
    return F


@dataclass
class ETS(Forecaster):
    h: int
    m: int = BINS_PER_DAY
    alphas: tuple[float, ...] = (0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9)
    gammas: tuple[float, ...] = (0.01, 0.05, 0.1, 0.2, 0.3)
    name: str = "ets"
    alpha: np.ndarray | None = field(default=None, repr=False)
    gamma: np.ndarray | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.min_history = 2 * self.m

    def fit(self, Y, fit_end, ctx):
        Yf = Y[:fit_end]
        n = Y.shape[1]
        best = np.full(n, np.inf)
        self.alpha, self.gamma = np.full(n, self.alphas[0]), np.full(n, self.gammas[0])
        idx = np.arange(self.m, fit_end - self.h)
        for a in self.alphas:
            for g in self.gammas:
                F = holt_winters_path(Yf, np.full(n, a), np.full(n, g), self.m, self.h)
                err = np.nanmean(np.abs(F[idx] - Yf[idx + self.h]), axis=0)
                better = err < best
                best[better], self.alpha[better], self.gamma[better] = err[better], a, g

    def predict(self, Y, origins, ctx):
        F = holt_winters_path(Y[: origins.max() + 1], self.alpha, self.gamma, self.m, self.h)
        return F[origins]


# ------------------------------------------------------------------- GBM
@dataclass
class GBM(Forecaster):
    """Pooled direct h-step gradient boosting over all target detectors."""

    h: int
    lags: tuple[int, ...] = (0, 1, 2, 3, 6, 12)
    roll: tuple[int, ...] = (3, 6, 12)
    max_iter: int = 300
    learning_rate: float = 0.05
    max_leaf_nodes: int = 31
    seed: int = 0
    name: str = "gbm"
    model: object | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.min_history = 7 * BINS_PER_DAY

    def features(self, Y: np.ndarray, origins: np.ndarray, ctx: dict) -> np.ndarray:
        """One row per (origin, detector); uses Y[<= origin] only."""
        T, n = Y.shape
        csum = np.vstack([np.zeros((1, n)), np.cumsum(Y, axis=0)])
        tod = ctx["time_of_day_bin"]
        dow = ctx["day_of_week"]
        up, down = ctx["upstream"], ctx["downstream"]
        hal = ctx.get("halting")
        rows = []
        for j in range(n):
            cols = [Y[origins - lag, j] for lag in self.lags]
            for w in self.roll:
                cols.append((csum[origins + 1, j] - csum[origins + 1 - w, j]) / w)
            cols.append(Y[origins, j] - Y[origins - 3, j])  # 15-min trend
            cols.append(Y[origins + self.h - BINS_PER_DAY, j])
            cols.append(Y[origins + self.h - 7 * BINS_PER_DAY, j])
            for nb in (up[j], down[j]):
                if nb is None:
                    cols += [np.full(len(origins), np.nan)] * 2
                else:
                    cols += [Y[origins, nb], Y[origins, nb] - Y[origins - 3, nb]]
            if hal is not None:
                cols.append(hal[origins, j])
            ftod = tod[origins + self.h]
            ang = 2 * np.pi * ftod / BINS_PER_DAY
            cols += [np.sin(ang), np.cos(ang), ftod.astype(float),
                     dow[origins + self.h].astype(float),
                     np.full(len(origins), float(j))]  # fmt: skip
            rows.append(np.column_stack(cols))
        return np.vstack(rows)  # detector-major: rows j*len(origins) ... (j+1)*len(origins)

    def fit(self, Y, fit_end, ctx):
        from sklearn.ensemble import HistGradientBoostingRegressor

        origins = np.arange(self.min_history, fit_end - self.h)
        X = self.features(Y, origins, ctx)
        y = np.concatenate([Y[origins + self.h, j] for j in range(Y.shape[1])])
        n_feat = X.shape[1]
        cat = np.zeros(n_feat, bool)
        cat[-1] = True  # detector id
        self.model = HistGradientBoostingRegressor(
            max_iter=self.max_iter, learning_rate=self.learning_rate,
            max_leaf_nodes=self.max_leaf_nodes, categorical_features=cat,
            random_state=self.seed,
        ).fit(X, y)  # fmt: skip

    def predict(self, Y, origins, ctx):
        X = self.features(Y, origins, ctx)
        p = self.model.predict(X)
        n = Y.shape[1]
        return np.clip(p.reshape(n, len(origins)).T, 0, None)


def build_models(names: list[str], h: int, seed: int = 0) -> list[Forecaster]:
    out: list[Forecaster] = []
    for name in names:
        if name == "naive":
            out.append(Naive(h))
        elif name == "snaive_day":
            out.append(SeasonalNaive(h, BINS_PER_DAY, "snaive_day"))
        elif name == "snaive_week":
            out.append(SeasonalNaive(h, 7 * BINS_PER_DAY, "snaive_week"))
        elif name == "ets":
            out.append(ETS(h))
        elif name == "gbm":
            out.append(GBM(h, seed=seed))
        else:
            raise ValueError(f"unknown model '{name}'")
    return out
