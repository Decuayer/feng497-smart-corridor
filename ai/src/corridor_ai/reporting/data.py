"""Loaders and statistics for the results report. Everything is read from ai/runs/."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sstats

from corridor_ai.common.paths import RUNS_DIR

FIXTURES = ("toy_corridor", "osm_corridor")
FIX_SHORT = {"toy_corridor": "toy", "osm_corridor": "OSM", "osm_corridor_v1": "OSM v1",
             "osm_corridor_v1_am_peak": "v1 am_peak",
             "osm_corridor_v1_am_peak_stress": "v1 am_peak stress"}  # fmt: skip
SCALES = (0.7, 1.0, 1.5)
RECOVERY_BOUND_S = 180

# Display names; order = Fixed-time, Webster, IPPO, DQN everywhere.
NAMES = {
    "fixed_time": "Fixed-time",
    "webster": "Webster",
    "actuated": "SUMO actuated (reference)",
    "ppo": "IPPO smoke",
    "ippo_mean": "IPPO (mean of 3 seeds)",
    "ippo": "IPPO (3 seeds pooled)",
    "ippo_s0": "IPPO seed 0",
    "ippo_s1": "IPPO seed 1",
    "ippo_s2": "IPPO seed 2",
    "dqn_s0": "DQN",
    "dqn": "DQN (3 seeds pooled)",
    "dqn_mean": "DQN (mean of 3 seeds)",
    "dqn3_s0": "DQN seed 0",
    "dqn3_s1": "DQN seed 1",
    "dqn3_s2": "DQN seed 2",
    "ippo301b_mean": "IPPO 30-min-trained (mean)",
    "ippo301b_s0": "IPPO 30-min-trained seed 0",
    "ippo301b_s1": "IPPO 30-min-trained seed 1",
    "ippo301b_s2": "IPPO 30-min-trained seed 2",
    "ippo1h_mean": "IPPO 1-h-trained (mean)",
    "ippo1h_s0": "IPPO 1-h-trained seed 0",
    "ippo1h_s1": "IPPO 1-h-trained seed 1",
    "ippo1h_s2": "IPPO 1-h-trained seed 2",
}
ORDER = list(NAMES)


def name(c: str) -> str:
    return NAMES.get(c, c)


def order_key(c: str) -> int:
    return ORDER.index(c) if c in ORDER else len(ORDER)


def rel(path: Path) -> str:
    """Path relative to the repository's src/ root, for 'Source' lines."""
    try:
        return str(Path(path).resolve().relative_to(RUNS_DIR.parents[1]))
    except ValueError:
        return str(path)


# ------------------------------------------------------------------ statistics
def ci95(values) -> float:
    v = np.asarray(values, dtype=float)
    v = v[~np.isnan(v)]
    if len(v) < 2:
        return float("nan")
    return float(sstats.t.ppf(0.975, len(v) - 1) * np.std(v, ddof=1) / math.sqrt(len(v)))


def wilcoxon_p(x, y) -> float:
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 2 or np.allclose(x, y):
        return float("nan")
    try:
        return float(sstats.wilcoxon(x, y).pvalue)
    except ValueError:
        return float("nan")


def pct(base: float, new: float) -> float:
    """Relative change new vs base in % (negative = lower)."""
    return 100.0 * (new - base) / base if base else float("nan")


def paired(df: pd.DataFrame, a: str, b: str, metric: str, key=("scale", "seed")):
    """Paired values of controller a and b (same scale and seed)."""
    xa = df[df.controller == a].set_index(list(key))[metric]
    xb = df[df.controller == b].set_index(list(key))[metric]
    idx = xa.index.intersection(xb.index)
    return xa.loc[idx].to_numpy(float), xb.loc[idx].to_numpy(float)


def compare(df: pd.DataFrame, ctrl: str, base: str, metric: str) -> dict:
    """Δ % of means, Wilcoxon p and per-seed wins (lower is better) of ctrl vs base."""
    x, b = paired(df, ctrl, base, metric)
    if not len(x):
        return {"delta_pct": np.nan, "p": np.nan, "wins": np.nan, "n": 0}
    return {"delta_pct": pct(b.mean(), x.mean()), "p": wilcoxon_p(x, b),
            "wins": int((x < b).sum()), "n": len(x)}  # fmt: skip


# --------------------------------------------------------------------- loaders
def read_csv(path: Path) -> pd.DataFrame:
    """CSV whose first line may be a '# disclaimer' comment.

    Only that line is skipped: OSM TLS ids contain '#' (e.g. ``…_#6more``), so pandas'
    ``comment='#'`` would cut rows short.
    """
    with open(path, encoding="utf-8") as fh:
        skip = 1 if fh.readline().startswith("#") else 0
    return pd.read_csv(path, skiprows=skip)


def eval_results(*dirs: Path) -> pd.DataFrame:
    """marl.evaluate results.csv files (one dir each, or shard parent dirs)."""
    frames = []
    for d in dirs:
        files = [d / "results.csv"] if (d / "results.csv").exists() else sorted(
            d.glob("*/results.csv"))  # fmt: skip
        frames += [read_csv(f) for f in files]
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    dup = df.duplicated(["fixture", "controller", "scale", "seed"])
    if dup.any():
        raise ValueError(f"duplicate evaluation rows in {dirs}")
    return df


def add_mean_group(df: pd.DataFrame, label: str, members: list[str]) -> pd.DataFrame:
    """Per (scale, seed) mean of the member controllers, as marl.evaluate --group does."""
    if label in set(df.controller) or not set(members) <= set(df.controller):
        return df
    sub = df[df.controller.isin(members)]
    num = sub.select_dtypes("number").columns.difference(["scale", "seed"])
    g = sub.groupby(["fixture", "scale", "seed"])[list(num)].mean().reset_index()
    g["controller"] = label
    return pd.concat([df, g], ignore_index=True)


def episodes(run_dir: Path) -> pd.DataFrame:
    return pd.read_csv(run_dir / "episodes.csv")


def tb_scalars(run_dir: Path, tags=("eval/mean_waiting_time_s", "eval/episode_return_mean")):
    """Deterministic evaluation curve on the fixed seed (TensorBoard), as a DataFrame."""
    from tensorboard.backend.event_processing.event_accumulator import (  # noqa: PLC0415
        EventAccumulator,
    )

    acc = EventAccumulator(str(run_dir), size_guidance={"scalars": 0})
    acc.Reload()
    out = {}
    for t in tags:
        if t in acc.Tags()["scalars"]:
            out[t] = {s.step: s.value for s in acc.Scalars(t)}
    return pd.DataFrame(out).sort_index()


# ----------------------------------------------------------------- 302 corridor
def corridor_dir(fixture: str, name_: str) -> Path:
    return RUNS_DIR / "emergency" / fixture / name_


def load_corridor(d: Path) -> dict[str, pd.DataFrame]:
    out = {k: read_csv(d / f"{k}.csv") for k in ("ev_trips", "runs", "recoveries")
           if (d / f"{k}.csv").exists()}  # fmt: skip
    runs = out["runs"]
    if "gridlocked" not in runs:
        runs["gridlocked"] = runs["evs_arrived"] < runs["evs"]
    runs["gridlocked"] = runs["gridlocked"].astype(str).str.lower().isin(["true", "1"])
    runs["preempt"] = runs["preempt"].astype(str).str.lower().isin(["true", "1"])
    return out


def corridor_row(data: dict, controllers: list[str], scale: float) -> dict:
    """302 KPIs for one base controller (several = pooled), recomputed from the CSVs.

    Mirrors corridor_ai.emergency.evaluate.summarise: improvement = 1 − median(pre)/median(base)
    over all EV trips; Wilcoxon over per-(policy, seed) mean EV transit pairs.
    """
    ev, runs, rec = data["ev_trips"], data["runs"], data["recoveries"]
    ev = ev[ev.controller.isin(controllers) & np.isclose(ev.scale, scale)]
    runs = runs[runs.controller.isin(controllers) & np.isclose(runs.scale, scale)]
    rec = rec[rec.controller.isin(controllers) & np.isclose(rec.scale, scale)]
    base = ev[ev.run == "base"].duration_s.to_numpy(float)
    pre = ev[ev.run == "preempt"].duration_s.to_numpy(float)
    per = ev.groupby(["controller", "seed", "run"]).duration_s.mean().unstack("run").dropna()
    pairs = runs.pivot_table(index=["controller", "seed"], columns="preempt",
                             values=["gridlocked", "non_ev_travel_s", "non_ev_waiting_s"],
                             aggfunc="first")  # fmt: skip
    gl_b = int(pairs[("gridlocked", False)].astype(bool).sum())
    gl_p = int(pairs[("gridlocked", True)].astype(bool).sum())
    induced = int((pairs[("gridlocked", True)].astype(bool)
                   & ~pairs[("gridlocked", False)].astype(bool)).sum())  # fmt: skip
    done = rec.recovery_s.dropna().to_numpy(float)
    nb, np_ = pairs[("non_ev_travel_s", False)].mean(), pairs[("non_ev_travel_s", True)].mean()
    wb, wp = pairs[("non_ev_waiting_s", False)].mean(), pairs[("non_ev_waiting_s", True)].mean()
    med_b, med_p = float(np.median(base)), float(np.median(pre))
    return {
        "seeds": int(len(pairs)),
        "evs": int(len(base)),
        "base_median_s": med_b,
        "pre_median_s": med_p,
        "base_mean_s": float(base.mean()),
        "pre_mean_s": float(pre.mean()),
        "improvement_median_pct": 100 * (1 - med_p / med_b),
        "improvement_mean_pct": 100 * (1 - pre.mean() / base.mean()),
        "p": wilcoxon_p(per["base"], per["preempt"]),
        "meets_50": bool(100 * (1 - med_p / med_b) >= 50),
        "releases": int(len(rec)),
        "recovered_le_180": int((done <= RECOVERY_BOUND_S).sum()),
        "recovered_share_pct": 100 * (done <= RECOVERY_BOUND_S).sum() / max(len(rec), 1),
        "censored": int(len(rec) - len(done)),
        "recovery_median_s": float(np.median(done)) if len(done) else np.nan,
        "recovery_p90_s": float(np.percentile(done, 90)) if len(done) else np.nan,
        "non_ev_travel_delta_pct": pct(nb, np_),
        "non_ev_waiting_delta_pct": pct(wb, wp),
        "gridlocked_base": gl_b,
        "gridlocked_pre": gl_p,
        "induced_gridlocks": induced,
        "safety_violations": int(runs.safety_violations.sum()),
        "drift": int(runs.drift.sum()),
        "runs": int(len(runs)),
    }


def summary_md_rows(path: Path) -> dict[tuple[str, float], dict[str, str]]:
    """Rows of a 302 summary.md table keyed by (controller, scale), for cross-checks."""
    lines = [ln for ln in path.read_text("utf-8").splitlines() if ln.startswith("| ")]
    header = [c.strip() for c in lines[0].strip("|").split("|")]
    out = {}
    for ln in lines[1:]:
        cells = [c.strip().replace("**", "") for c in ln.strip("|").split("|")]
        if len(cells) != len(header) or cells[0] in ("Controller", "---"):
            continue
        row = dict(zip(header, cells, strict=True))
        out[(row["Controller"], float(row["Scale"]))] = row
    return out


def first_float(text: str) -> float:
    m = re.search(r"-?\d+(\.\d+)?", text)
    return float(m.group()) if m else float("nan")


# --------------------------------------------------------------- 303 artefacts
def forecast_metrics() -> dict:
    return json.loads((RUNS_DIR / "forecasting/toy_28d/backtest/metrics.json").read_text("utf-8"))


def alert_metrics() -> dict:
    return json.loads((RUNS_DIR / "forecasting/toy_28d/alerts/alerts.json").read_text("utf-8"))


def llm_metrics(logs: str, ev: str) -> dict | None:
    p = RUNS_DIR / "decision_support" / logs / ev / "metrics.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else None
