"""Rolling-origin backtest of 15-min-ahead density forecasts (TASK-303).

    python -m corridor_ai.forecasting.backtest --data ai/runs/forecasting/toy_28d \\
        --out ai/runs/forecasting/toy_28d/backtest

Protocol (``configs/forecasting.yaml``):
* 5-min bins; target = density of the arterial approach detectors in the bin
  ``h = 3`` bins (15 min) after the origin;
* the first ``train_days`` days are the initial training window; the test
  covers all later days, with an origin every ``origin_every`` bins (15 min)
  and an **expanding** window;
* models are refitted at the start of every test day on all data before it
  (ASSUMPTION, for compute). Within the day every origin uses all data up to
  and including the origin;
* metrics: MAE, RMSE, MAPE (only bins with actual >= ``mape_eps``, because
  MAPE is unstable near zero), MASE (scaled by the in-sample h-step naive MAE
  of the initial training window). Reported per detector and pooled, overall
  and for peak periods;
* success criterion (ASSUMPTION): the best model beats naive and both
  seasonal-naive baselines on pooled MAE and RMSE;
* bottleneck alerts: P(density > threshold at t + h), from a Gaussian error
  model whose sigma is the model's RMSE on the previous test days (initial
  value: in-sample RMSE). Precision / recall / F1 for alert levels P >= 0.5 and
  P >= 0.3.

IZUM (``--izum``): supplementary day-ahead backtest of daily peak-window
counts (no 15-min data exists there, see izum_loader.py).
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sstats

from corridor_ai.forecasting.models import BINS_PER_DAY, Forecaster, build_models

PEAK_HOURS = ((7, 10), (16, 20))


@dataclass(frozen=True)
class BacktestConfig:
    bin_min: int = 5
    horizon_bins: int = 3
    origin_every: int = 3
    train_days: int = 14
    models: tuple[str, ...] = ("naive", "snaive_day", "snaive_week", "ets", "gbm")
    baselines: tuple[str, ...] = ("naive", "snaive_day", "snaive_week")
    mape_eps: float = 2.0  # veh/km/lane
    alert_threshold: float = 40.0  # veh/km/lane, ASSUMPTION ("heavy congestion")
    alert_levels: tuple[float, ...] = (0.5, 0.3)
    targets: str = "arterial"  # "arterial" or "all"
    seed: int = 0


# ---------------------------------------------------------------- dataset
@dataclass
class Dataset:
    times: pd.DatetimeIndex
    detectors: list[str]
    Y: np.ndarray  # density, time x detector
    H: np.ndarray  # halting vehicles, time x detector
    ctx: dict = field(default_factory=dict)


def neighbours(detectors: list[str], order: list[str]) -> tuple[list, list]:
    """Upstream / downstream detector index on the corridor (W->E order of intersections)."""
    pos = {d: i for i, d in enumerate(detectors)}
    up, down = [], []
    for d in detectors:
        cid, appr = d.split(":")
        k = order.index(cid)
        if appr == "eb":
            u, w = k - 1, k + 1
        elif appr == "wb":
            u, w = k + 1, k - 1
        else:
            up.append(None)
            down.append(None)
            continue

        def idx(i, appr=appr):
            return pos.get(f"{order[i]}:{appr}") if 0 <= i < len(order) else None

        up.append(idx(u))
        down.append(idx(w))
    return up, down


def load_dataset(data_dir: Path, cfg: BacktestConfig, order: list[str]) -> Dataset:
    files = sorted(Path(data_dir).glob("density_day*.csv.gz"))
    if not files:
        raise FileNotFoundError(f"no density_day*.csv.gz in {data_dir}")
    df = pd.concat([pd.read_csv(f, parse_dates=["time"]) for f in files])
    if cfg.targets == "arterial":
        df = df[df["detector_id"].str.endswith((":eb", ":wb"))]
    rule = f"{cfg.bin_min}min"
    dens = df.pivot(index="time", columns="detector_id", values="density").resample(rule).mean()
    halt = df.pivot(index="time", columns="detector_id", values="halting").resample(rule).mean()
    dets = sorted(dens.columns, key=lambda d: (order.index(d.split(":")[0]), d.split(":")[1]))
    dens, halt = dens[dets], halt[dets]
    if dens.isna().any().any():
        raise ValueError("density series has gaps")
    up, down = neighbours(dets, order)
    t = dens.index
    ctx = {"time_of_day_bin": ((t.hour * 60 + t.minute) // cfg.bin_min).to_numpy(),
           "day_of_week": t.day_of_week.to_numpy(), "upstream": up, "downstream": down,
           "halting": halt.to_numpy()}  # fmt: skip
    return Dataset(t, dets, dens.to_numpy(), halt.to_numpy(), ctx)


# ---------------------------------------------------------------- metrics
def metrics(pred: np.ndarray, act: np.ndarray, eps: float, mase_scale: float) -> dict:
    err = pred - act
    ok = act >= eps
    return {
        "MAE": float(np.mean(np.abs(err))),
        "RMSE": float(np.sqrt(np.mean(err**2))),
        "MAPE_%": float(100 * np.mean(np.abs(err[ok]) / act[ok])) if ok.any() else float("nan"),
        "MASE": float(np.mean(np.abs(err)) / mase_scale) if mase_scale > 0 else float("nan"),
        "n": int(err.size),
    }


def alert_scores(prob: np.ndarray, act: np.ndarray, thr: float, level: float) -> dict:
    alert, event = prob >= level, act > thr
    tp = int((alert & event).sum())
    fp = int((alert & ~event).sum())
    fn = int((~alert & event).sum())
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if tp else 0.0
    return {"level": level, "precision": prec, "recall": rec, "F1": f1, "events": int(event.sum()),
            "alerts": int(alert.sum())}  # fmt: skip


# --------------------------------------------------------------- backtest
def rolling_origin(ds: Dataset, cfg: BacktestConfig) -> dict:
    """Run every model; return forecasts at each test origin and the actuals."""
    h, Y = cfg.horizon_bins, ds.Y
    n_days = len(Y) // BINS_PER_DAY
    if n_days <= cfg.train_days:
        raise ValueError(f"need more than {cfg.train_days} days, have {n_days}")
    models: list[Forecaster] = build_models(list(cfg.models), h, cfg.seed)
    test_origins, preds = [], {m.name: [] for m in models}
    insample_rmse = {}
    for day in range(cfg.train_days, n_days):
        start = day * BINS_PER_DAY
        end = min((day + 1) * BINS_PER_DAY, len(Y) - h)
        origins = np.arange(start, end, cfg.origin_every)
        origins = origins[origins + h < len(Y)]
        for m in models:
            m.fit(Y, start, ds.ctx)
            if day == cfg.train_days:  # in-sample sigma for the first test day's alerts
                o = np.arange(max(m.min_history, start - BINS_PER_DAY), start - h, cfg.origin_every)
                r = m.predict(Y, o, ds.ctx) - Y[o + h]
                insample_rmse[m.name] = float(np.sqrt(np.nanmean(r**2)))
            preds[m.name].append(m.predict(Y, origins, ds.ctx))
        test_origins.append(origins)
    origins = np.concatenate(test_origins)
    return {"origins": origins, "actual": Y[origins + h],
            "pred": {k: np.vstack(v) for k, v in preds.items()},
            "day_of_origin": origins // BINS_PER_DAY, "insample_rmse": insample_rmse}  # fmt: skip


def alert_probabilities(res: dict, name: str, thr: float) -> np.ndarray:
    """P(y > thr) per origin/detector; sigma = RMSE on previous test days (no leakage)."""
    pred, act, days = res["pred"][name], res["actual"], res["day_of_origin"]
    prob = np.empty_like(pred)
    sq_sum, cnt = 0.0, 0
    for d in np.unique(days):
        sel = days == d
        sigma = np.sqrt(sq_sum / cnt) if cnt else res["insample_rmse"][name]
        prob[sel] = 1 - sstats.norm.cdf(thr, loc=pred[sel], scale=max(sigma, 1e-6))
        sq_sum += float(np.sum((pred[sel] - act[sel]) ** 2))
        cnt += pred[sel].size
    return prob


def peak_mask(times: pd.DatetimeIndex) -> np.ndarray:
    hr = times.hour
    return np.any([(hr >= a) & (hr < b) for a, b in PEAK_HOURS], axis=0)


def evaluate(ds: Dataset, cfg: BacktestConfig) -> dict:
    res = rolling_origin(ds, cfg)
    h = cfg.horizon_bins
    train_end = cfg.train_days * BINS_PER_DAY
    Ytr = ds.Y[:train_end]
    scale = np.mean(np.abs(Ytr[h:] - Ytr[:-h]), axis=0)  # in-sample h-step naive MAE
    target_times = ds.times[res["origins"] + h]
    peak = peak_mask(target_times)
    out = {"config": asdict(cfg), "detectors": ds.detectors, "n_origins": int(len(res["origins"])),
           "test_days": int(len(np.unique(res["day_of_origin"]))),
           "test_period": [str(target_times.min()), str(target_times.max())],
           "pooled": {}, "pooled_peak": {}, "per_detector": {}, "alerts": {}}  # fmt: skip
    act = res["actual"]
    for name, pred in res["pred"].items():
        out["pooled"][name] = metrics(pred, act, cfg.mape_eps, float(scale.mean()))
        out["pooled_peak"][name] = metrics(pred[peak], act[peak], cfg.mape_eps, float(scale.mean()))
        out["per_detector"][name] = {
            d: metrics(pred[:, j], act[:, j], cfg.mape_eps, float(scale[j]))
            for j, d in enumerate(ds.detectors)
        }
        prob = alert_probabilities(res, name, cfg.alert_threshold)
        out["alerts"][name] = [alert_scores(prob, act, cfg.alert_threshold, lv)
                               for lv in cfg.alert_levels]  # fmt: skip
    models = [m for m in out["pooled"] if m not in cfg.baselines]
    best = min(models, key=lambda m: out["pooled"][m]["MAE"]) if models else None
    base = {k: out["pooled"][k] for k in cfg.baselines if k in out["pooled"]}
    out["best_model"] = best
    if best:
        b = out["pooled"][best]
        out["beats_baselines"] = {
            k: {"MAE": b["MAE"] < v["MAE"], "RMSE": b["RMSE"] < v["RMSE"]} for k, v in base.items()
        }
        out["success"] = all(x["MAE"] and x["RMSE"] for x in out["beats_baselines"].values())
        wins = {k: sum(out["per_detector"][best][d]["MAE"] < out["per_detector"][k][d]["MAE"]
                       for d in ds.detectors) for k in base}  # fmt: skip
        out["per_detector_wins_mae"] = wins
        # paired test on per-origin pooled absolute errors (Wilcoxon), best vs each baseline
        e_best = np.abs(res["pred"][best] - act).mean(axis=1)
        out["wilcoxon_p"] = {}
        for k in base:
            e_k = np.abs(res["pred"][k] - act).mean(axis=1)
            out["wilcoxon_p"][k] = float(sstats.wilcoxon(e_best, e_k).pvalue)
    out["_res"] = res
    return out


# ------------------------------------------------------------------ IZUM
def izum_day_ahead(wide: pd.DataFrame, test_days: int = 365, refit_every: int = 30,
                   seed: int = 0) -> dict:  # fmt: skip
    """Day-ahead backtest of daily peak-window counts (supplementary; veh/h).

    Origins are all calendar days in the last ``test_days`` days. A forecast for
    day D is scored if a count exists on D. Models: naive (last available
    count), seasonal-naive (same weekday, most recent available within 4 weeks,
    else naive), GBM (lags of the last available values, weekday, month, series
    id), refitted every ``refit_every`` days on all data before the origin.
    """
    from sklearn.ensemble import HistGradientBoostingRegressor

    dates = wide.index
    cols = list(wide.columns)
    V = wide.to_numpy()
    T, n = V.shape
    last = np.full((T, n), np.nan)  # last available value strictly before day t
    for t in range(1, T):
        last[t] = np.where(np.isnan(V[t - 1]), last[t - 1], V[t - 1])
    sweek = np.full((T, n), np.nan)
    for t in range(T):
        for k in (7, 14, 21, 28):
            if t - k >= 0:
                cand = V[t - k]
                sweek[t] = np.where(np.isnan(sweek[t]), cand, sweek[t])
    sweek = np.where(np.isnan(sweek), last, sweek)
    roll = pd.DataFrame(V).shift(1).rolling(28, min_periods=3).mean().to_numpy()

    def feats(t_idx):
        rows = []
        for j in range(n):
            rows.append(np.column_stack([last[t_idx, j], sweek[t_idx, j], roll[t_idx, j],
                                         dates[t_idx].day_of_week, dates[t_idx].month,
                                         np.full(len(t_idx), j)]))  # fmt: skip
        return np.vstack(rows)

    test_start = T - test_days
    preds = {"naive": [], "snaive_week": [], "gbm": []}
    acts, days, model = [], [], None
    for t0 in range(test_start, T, refit_every):
        tr = np.arange(30, t0)
        Xtr = feats(tr)
        ytr = V[tr].T.reshape(-1)
        ok = ~np.isnan(ytr)
        cat = np.zeros(Xtr.shape[1], bool)
        cat[-1] = True
        model = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05,
                                              categorical_features=cat,
                                              random_state=seed).fit(Xtr[ok], ytr[ok])  # fmt: skip
        te = np.arange(t0, min(t0 + refit_every, T))
        a = V[te].T.reshape(-1)
        keep = ~np.isnan(a)
        preds["gbm"].append(model.predict(feats(te))[keep])
        preds["naive"].append(last[te].T.reshape(-1)[keep])
        preds["snaive_week"].append(sweek[te].T.reshape(-1)[keep])
        acts.append(a[keep])
        days.append(np.tile(te, n)[keep])
    act = np.concatenate(acts)
    out = {
        "series": cols,
        "n_forecasts": int(len(act)),
        "test_period": [str(dates[test_start].date()), str(dates[-1].date())],
        "pooled": {},
    }
    for k, v in preds.items():
        p = np.concatenate(v)
        ok = ~np.isnan(p)
        out["pooled"][k] = metrics(p[ok], act[ok], 1.0, 1.0) | {"MASE": float("nan")}
    out["gbm_vs"] = {
        k: mae_change(
            act, np.concatenate(preds["gbm"]), np.concatenate(preds[k]), np.concatenate(days), seed
        )  # fmt: skip
        for k in ("naive", "snaive_week")
    }
    return out


def mae_change(act, model, base, day, seed: int = 0, draws: int = 2000) -> dict:
    """MAE of ``model`` against ``base`` in % (negative = better), with a 95 % interval from
    drawing whole weeks: errors of the same week are not independent."""
    ok = ~(np.isnan(model) | np.isnan(base))
    em, eb, week = np.abs(model - act)[ok], np.abs(base - act)[ok], day[ok] // 7
    weeks, idx = np.unique(week, return_inverse=True)
    sm, sb = np.bincount(idx, em), np.bincount(idx, eb)
    pick = np.random.default_rng(seed).integers(0, len(weeks), (draws, len(weeks)))
    boot = 100 * (sm[pick].sum(1) / sb[pick].sum(1) - 1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    change = 100 * (sm.sum() / sb.sum() - 1)
    return {
        "n": int(ok.sum()),
        "weeks": len(weeks),
        "mae_change_pct": change,
        "ci95": [float(lo), float(hi)],
    }


# ---------------------------------------------------------------- report
def report_md(out: dict, disclaimer: str, izum: dict | None = None) -> str:
    cfg = out["config"]
    L = [f"# 15-min density forecast backtest: {disclaimer.split('.')[0]}", "",
         f"> **{disclaimer}**", "",
         f"Rolling origin, expanding window; target = mean density (veh/km/lane) of the "
         f"{cfg['bin_min']}-min bin {cfg['horizon_bins'] * cfg['bin_min']} min ahead; "
         f"origins every {cfg['origin_every'] * cfg['bin_min']} min over {out['test_days']} "
         f"test days ({out['test_period'][0]} – {out['test_period'][1]}), {out['n_origins']} "
         f"origins × {len(out['detectors'])} arterial detectors. Models refitted daily. MAPE "
         f"excludes actuals < {cfg['mape_eps']:g}. MASE scaled by the in-sample 15-min naive "
         "MAE.", ""]  # fmt: skip
    sections = (("All test origins", "pooled"), ("Peak periods (07–10, 16–20)", "pooled_peak"))
    for title, key in sections:
        L += [f"## {title}", "", "| Model | MAE | RMSE | MAPE % | MASE |", "|---|---|---|---|---|"]
        for m, v in out[key].items():
            mark = " **(best)**" if m == out.get("best_model") else ""
            L.append(f"| {m}{mark} | {v['MAE']:.2f} | {v['RMSE']:.2f} | {v['MAPE_%']:.1f} | "
                     f"{v['MASE']:.3f} |")  # fmt: skip
        L.append("")
    if out.get("best_model"):
        L += [f"**Success criterion** (best model beats naive and seasonal-naive on pooled MAE and "
              f"RMSE): **{'met' if out['success'] else 'not met'}**. Best = `{out['best_model']}`; "
              "per-detector MAE wins: "
              + ", ".join(f"vs {k} {v}/{len(out['detectors'])}"
                          for k, v in out["per_detector_wins_mae"].items())
              + "; paired Wilcoxon p (per-origin mean abs. error): "
              + ", ".join(f"vs {k} {p:.2g}" for k, p in out["wilcoxon_p"].items())
              + ".", ""]  # fmt: skip
    L += [
        f"## Bottleneck alerts: density > {cfg['alert_threshold']:g} veh/km/lane at t + 15 min",
        "",
        "| Model | P ≥ | Precision | Recall | F1 | Events | Alerts |",
        "|---|---|---|---|---|---|---|",
    ]
    for m, rows in out["alerts"].items():
        for r in rows:
            L.append(f"| {m} | {r['level']:g} | {r['precision']:.2f} | {r['recall']:.2f} | "
                     f"{r['F1']:.2f} | {r['events']} | {r['alerts']} |")  # fmt: skip
    L.append("")
    L += ["## Per detector (MAE)", "",
          "| Detector | " + " | ".join(out["per_detector"]) + " |",
          "|---|" + "---|" * len(out["per_detector"])]  # fmt: skip
    for d in out["detectors"]:
        L.append(f"| {d} | " + " | ".join(f"{out['per_detector'][m][d]['MAE']:.2f}"
                                          for m in out["per_detector"]) + " |")  # fmt: skip
    L.append("")
    if izum:
        L += ["## Supplementary: IZUM day-ahead peak-window counts (real data, veh/h)", "",
              f"{len(izum['series'])} series (artery → direction | window), test "
              f"{izum['test_period'][0]} – {izum['test_period'][1]}, {izum['n_forecasts']} "
              "forecasts. **Not a 15-min forecast**: IZUM has no consecutive 15-min windows.", "",
              "| Model | MAE | RMSE | MAPE % |", "|---|---|---|---|"]  # fmt: skip
        for m, v in izum["pooled"].items():
            L.append(f"| {m} | {v['MAE']:.0f} | {v['RMSE']:.0f} | {v['MAPE_%']:.1f} |")
        L.append("")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> None:
    from corridor_ai.common.registry import load_fixture
    from corridor_ai.forecasting.config import load_forecasting_config

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--config", default="ai/configs/forecasting.yaml")
    p.add_argument("--data", type=Path, required=True, help="directory with density_day*.csv.gz")
    p.add_argument("--out", type=Path)
    p.add_argument("--izum", action="store_true", help="also run the IZUM day-ahead backtest")
    args = p.parse_args(argv)
    fcfg = load_forecasting_config(args.config)
    fixture = load_fixture(fcfg.scenario.fixture)
    ds = load_dataset(args.data, fcfg.backtest, list(fixture.agents))
    out = evaluate(ds, fcfg.backtest)
    izum = None
    if args.izum:
        from corridor_ai.forecasting.izum_loader import counts_path, daily_series, load_counts

        izum = izum_day_ahead(daily_series(load_counts(counts_path(fcfg.izum_counts_path))),
                              seed=fcfg.backtest.seed)  # fmt: skip
    dest = args.out or args.data / "backtest"
    dest.mkdir(parents=True, exist_ok=True)
    res = out.pop("_res")
    np.savez_compressed(dest / "forecasts.npz", origins=res["origins"], actual=res["actual"],
                        **{f"pred_{k}": v for k, v in res["pred"].items()})  # fmt: skip
    (dest / "metrics.json").write_text(json.dumps(out | {"izum": izum}, indent=1, default=float),
                                       "utf-8")  # fmt: skip
    text = report_md(out, fixture.disclaimer, izum)
    (dest / "summary.md").write_text(text, "utf-8")
    print(text)
    print(f"results: {dest}")


if __name__ == "__main__":
    main()
