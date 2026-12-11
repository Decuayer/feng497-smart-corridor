"""Slide-ready matplotlib figures (16:9, 200 dpi, Okabe-Ito colourblind-safe palette)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from corridor_ai.reporting.data import FIX_SHORT, ci95, compare, name  # noqa: E402

DPI = 200
SIZE = (13.33, 7.5)  # 16:9 inches
FOOT = "Placeholder fixture: relative results, not the real digital twin."
# Okabe-Ito; one fixed colour per controller.
COLORS = {
    "fixed_time": "#7F7F7F",
    "webster": "#E69F00",
    "ippo_mean": "#0072B2",
    "ippo": "#0072B2",
    "ppo": "#0072B2",
    "ippo301b_mean": "#0072B2",
    "ippo1h_mean": "#56B4E9",
    "dqn_s0": "#009E73",
    "dqn_mean": "#009E73",
    "actuated": "#CC79A7",
}
PRE = "#D55E00"  # preemption
BASE = "#BBBBBB"  # no preemption
MODEL_COLORS = {"naive": "#7F7F7F", "snaive_day": "#CC79A7", "snaive_week": "#E69F00",
                "ets": "#56B4E9", "gbm": "#009E73"}  # fmt: skip
MODEL_NAMES = {"naive": "Naive", "snaive_day": "Seasonal-naive (day)",
               "snaive_week": "Seasonal-naive (week)", "ets": "ETS", "gbm": "GBM"}  # fmt: skip

plt.rcParams.update({
    "font.size": 15, "axes.titlesize": 17, "axes.labelsize": 15, "legend.fontsize": 13,
    "xtick.labelsize": 13, "ytick.labelsize": 13, "axes.spines.top": False,
    "axes.spines.right": False, "figure.dpi": DPI, "savefig.dpi": DPI,
})  # fmt: skip


def _save(fig, path: Path, foot: str = FOOT) -> Path:
    fig.text(0.995, 0.005, foot, ha="right", va="bottom", fontsize=11, color="#555555", ma="right",
             style="italic")  # fmt: skip
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


# Short tick labels for bar charts (full names are in the captions and tables).
SHORT = {"fixed_time": "Fixed", "webster": "Webster", "actuated": "Actuated", "ppo": "IPPO",
         "ippo_mean": "IPPO", "ippo301b_mean": "IPPO-30m", "ippo1h_mean": "IPPO-1h",
         "dqn_s0": "DQN", "dqn_mean": "DQN"}  # fmt: skip


def short(c: str) -> str:
    return SHORT.get(c, name(c))


TICK_NAMES = {"snaive_day": "Same time\nyesterday", "snaive_week": "Same time\nlast week"}


def waiting_bars(df: pd.DataFrame, controllers: list[str], path: Path, title: str) -> Path:
    """Mean waiting ± 95 % CI per controller; panels = fixture × demand scale."""
    fixtures = [f for f in FIX_SHORT if f in set(df.fixture)]
    scales = sorted(set(df.scale))
    fig, axes = plt.subplots(len(fixtures), len(scales), figsize=SIZE, squeeze=False)
    for i, fx in enumerate(fixtures):
        for j, sc in enumerate(scales):
            ax = axes[i][j]
            sub = df[(df.fixture == fx) & np.isclose(df.scale, sc)]
            vals = [sub[sub.controller == c].mean_waiting_time_s for c in controllers]
            m = [v.mean() for v in vals]
            e = [ci95(v) for v in vals]
            x = np.arange(len(controllers))
            ax.bar(x, m, yerr=e, capsize=5, color=[COLORS.get(c, "#333") for c in controllers],
                   edgecolor="black", linewidth=0.6)  # fmt: skip
            for xi, (mi, ei) in enumerate(zip(m, e, strict=True)):
                ax.text(xi, mi + (ei if ei == ei else 0), f"{mi:.0f}", ha="center",
                        va="bottom", fontsize=12)  # fmt: skip
            if len(controllers) > 4:  # 5 bars: rotate so the labels never touch
                ax.set_xticks(x, [short(c) for c in controllers], rotation=30, ha="right",
                              rotation_mode="anchor", fontsize=13)  # fmt: skip
            else:
                ax.set_xticks(x, [short(c) for c in controllers])
            ax.set_title(
                f"{FIX_SHORT[fx]}, demand {sc:.1f}"
                + (" †" if fx == "osm_corridor" and sc == 1.5 else "")
            )
            if j == 0:
                ax.set_ylabel("Mean waiting (s / veh)")
            ax.margins(y=0.15)
    fig.suptitle(title, fontweight="bold")
    fig.tight_layout(rect=(0, 0.05, 1, 0.96))
    key = ""
    if {"ippo301b_mean", "ippo1h_mean"} & set(controllers):
        key = "\nIPPO-30m / IPPO-1h = IPPO trained on 30-min / 1-h episodes (mean of 3 seeds)."
    elif "ippo_mean" in controllers:
        both = "IPPO and DQN" if "dqn_mean" in controllers else "IPPO"
        key = f"  {both} = mean of 3 seeds."
    return _save(fig, path, FOOT + "  Error bars: 95 % CI over 10 seeds." + key)


def improvement_heatmap(df: pd.DataFrame, controllers: list[str], path: Path) -> Path:
    """% change of mean waiting vs fixed-time and vs Webster, with Wilcoxon significance."""
    fixtures = [f for f in FIX_SHORT if f in set(df.fixture)]
    scales = sorted(set(df.scale))
    fig, axes = plt.subplots(1, 2, figsize=SIZE)
    for ax, base in zip(axes, ("fixed_time", "webster"), strict=True):
        rows = ["webster", *[c for c in controllers if c != "webster"]]  # same rows both sides
        cols = [(fx, sc) for fx in fixtures for sc in scales]
        mat = np.full((len(rows), len(cols)), np.nan)
        sig = np.zeros_like(mat, dtype=bool)
        for i, c in enumerate(rows):
            for j, (fx, sc) in enumerate(cols):
                if c == base:
                    continue  # the reference itself
                sub = df[(df.fixture == fx) & np.isclose(df.scale, sc)]
                r = compare(sub, c, base, "mean_waiting_time_s")
                mat[i, j], sig[i, j] = r["delta_pct"], r["p"] < 0.05
        lim = 40
        im = ax.imshow(np.clip(mat, -lim, lim), cmap="PuOr_r", vmin=-lim, vmax=lim,
                       aspect="auto")  # fmt: skip
        for i in range(len(rows)):
            for j in range(len(cols)):
                v = mat[i, j]
                if np.isnan(v):
                    ax.text(
                        j,
                        i,
                        "ref." if rows[i] == base else "–",
                        ha="center",
                        va="center",
                        fontsize=11,
                        color="#555555",
                    )
                    continue
                ax.text(j, i, f"{v:+.0f} %" + ("*" if sig[i, j] else ""), ha="center",
                        va="center", fontsize=11,
                        color="white" if abs(v) > 28 else "black")  # fmt: skip
        ax.set_xticks(range(len(cols)), [f"{FIX_SHORT[f]}\n{s:.1f}" for f, s in cols])
        ax.set_yticks(range(len(rows)), [name(c).replace(" (mean of 3 seeds)", "")
                                         for c in rows])  # fmt: skip
        ax.set_title(f"vs {name(base)}")
        ax.spines[:].set_visible(False)
        if base != "fixed_time":
            ax.tick_params(labelleft=False)  # same rows as the left panel
    fig.colorbar(im, ax=axes, shrink=0.8, label="Δ mean waiting (%)  (negative = better)")
    fig.suptitle("Change in mean waiting time per vehicle (demand scale under each fixture)",
                 fontweight="bold")  # fmt: skip
    return _save(fig, path, FOOT + "  * = Wilcoxon p < 0.05 (10 paired seeds); colour "
                 "clipped at ±40 %.")  # fmt: skip


def learning_curves(curves: dict[str, list[pd.DataFrame]], path: Path, title: str,
                    colors: dict[str, str]) -> Path:  # fmt: skip
    """curves: label -> list of per-seed DataFrames (index = episode, columns = metrics)."""
    metrics = [("eval/episode_return_mean", "Return (higher = better)"),
               ("eval/mean_waiting_time_s", "Mean waiting (s / veh)")]  # fmt: skip
    fig, axes = plt.subplots(1, 2, figsize=SIZE)
    for ax, (m, lab) in zip(axes, metrics, strict=True):
        for label, runs in curves.items():
            frames = [r[m].rename(i) for i, r in enumerate(runs) if m in r]
            if not frames:
                continue
            mat = pd.concat(frames, axis=1)
            mean = mat.mean(axis=1)
            col = colors.get(label, "#333")
            ax.plot(mean.index, mean.values, color=col, lw=2.4,
                    label=f"{label} (n={mat.shape[1]})")  # fmt: skip
            if mat.shape[1] > 1:
                ax.fill_between(mean.index, mat.min(axis=1), mat.max(axis=1), color=col,
                                alpha=0.2, lw=0)  # fmt: skip
        ax.set_xlabel("Training episode")
        ax.set_ylabel(lab)
        ax.grid(alpha=0.3)
    axes[0].legend(loc="lower right")
    fig.suptitle(title, fontweight="bold")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    return _save(fig, path, FOOT + "  Deterministic evaluation episode on fixed seed 999; "
                 "line = mean, band = min–max over training seeds.")  # fmt: skip


def kl_vs_scale(series: dict[str, pd.DataFrame], path: Path, title: str) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=SIZE)
    cols = {"30-min-trained (301b)": "#0072B2", "1-h-trained": "#56B4E9",
            "osm_corridor (v0)": "#D55E00", "osm_corridor_v1": "#0072B2"}  # fmt: skip
    for label, ep in series.items():
        c = cols.get(label, "#333")
        axes[0].scatter(ep.scale, ep.approx_kl.clip(lower=1e-6), s=10, alpha=0.5, color=c,
                        label=label)  # fmt: skip
        axes[1].scatter(ep.scale, ep.sim_teleports, s=10, alpha=0.5, color=c, label=label)
    axes[0].set_yscale("log")
    axes[0].set_ylabel("PPO approx. KL per update (log)")
    axes[0].axhline(1e-4, color="black", ls="--", lw=1)
    axes[0].text(
        0.81,
        1.3e-4,
        "KL = 1e-4 (policy barely changes)",
        fontsize=12,
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.85, "pad": 2},
    )
    axes[1].set_ylabel("Teleports in the episode (gridlock signal)")
    for ax in axes:
        ax.set_xlabel("Training demand scale of the episode")
        ax.grid(alpha=0.3)
    axes[1].legend(markerscale=3)
    fig.suptitle(title, fontweight="bold")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    return _save(fig, path, FOOT + "  Each dot = one training episode (3 seeds pooled).")


def ev_boxes(panels: list[dict], path: Path, title: str) -> Path:
    """panels: {'title', 'groups': [(label, base_array, pre_array)]}."""
    n = len(panels)
    fig, axes = plt.subplots(1, n, figsize=SIZE, squeeze=False)
    for ax, p in zip(axes[0], panels, strict=True):
        pos, data, cols, ticks = [], [], [], []
        for k, (label, b, pr) in enumerate(p["groups"]):
            x = 3 * k
            pos += [x, x + 1]
            data += [b, pr]
            cols += [BASE, PRE]
            ticks.append((x + 0.5, label))
            target = 0.5 * np.median(b)
            ax.hlines(target, x - 0.5, x + 1.5, colors="black", linestyles="--", lw=1.6)
        bp = ax.boxplot(data, positions=pos, widths=0.8, patch_artist=True, showfliers=True,
                        flierprops={"markersize": 3, "alpha": 0.4},
                        medianprops={"color": "black", "lw": 2})  # fmt: skip
        for patch, c in zip(bp["boxes"], cols, strict=True):
            patch.set_facecolor(c)
        ax.set_xticks([t[0] for t in ticks], [t[1] for t in ticks])
        ax.set_title(p["title"])
        ax.grid(axis="y", alpha=0.3)
        top = np.percentile(np.concatenate(data), 99)
        ax.set_ylim(0, top * 1.08)
    axes[0][0].set_ylabel("EV transit time over the KPI route (s)")
    handles = [Patch(color=BASE, label="No preemption (baseline)"),
               Patch(color=PRE, label="With preemption"),
               plt.Line2D([], [], color="black", ls="--", label="50 % target (½ × baseline "
                          "median)")]  # fmt: skip
    fig.suptitle(title, fontweight="bold")
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.945), ncol=3,
               frameon=False)  # fmt: skip
    fig.tight_layout(rect=(0, 0.03, 1, 0.88))
    return _save(fig, path, FOOT + "  Boxes: EV trips pooled over seeds; y axis cut at the "
                 "99th percentile.")  # fmt: skip


def webster_sweep(sweep: pd.DataFrame, refs: dict, path: Path) -> Path:
    keys = list(dict.fromkeys(zip(sweep.fixture, sweep.scale, strict=True)))
    fig, axes = plt.subplots(1, len(keys), figsize=SIZE, squeeze=False)
    for ax, (fx, sc) in zip(axes[0], keys, strict=True):
        sub = sweep[(sweep.fixture == fx) & np.isclose(sweep.scale, sc)]
        g = sub.groupby("saturation_flow").mean_waiting_time_s
        m = g.mean()
        e = g.apply(ci95)
        ax.errorbar(m.index, m.values, yerr=e.values, color=COLORS["webster"], marker="o",
                    lw=2.4, capsize=4, label="Webster")  # fmt: skip
        r = refs[(fx, sc)]
        ax.axhline(r["dqn"], color=COLORS["dqn_s0"], lw=2, ls="-", label="DQN (301b)")
        ax.axhline(r["fixed"], color=COLORS["fixed_time"], lw=2, ls=":", label="Fixed-time")
        ax.axvline(1800, color="black", lw=1, ls="--")
        ax.set_title(f"{FIX_SHORT[fx]}, demand {sc:.1f}")
        ax.set_xlabel("Saturation flow s\n(veh/h/lane)")
        ax.set_xticks([1500, 1700, 1900])
        ax.grid(alpha=0.3)
        lo = min(m.min(), r["dqn"]) * 0.8
        hi = max(m.max(), r["dqn"]) * 1.25
        if r["fixed"] < hi * 1.6:
            hi = max(hi, r["fixed"] * 1.1)
        ax.set_ylim(lo, hi)
        if r["fixed"] > hi:
            ax.text(1500, hi * 0.97, f"Fixed-time: {r['fixed']:.0f} s (off scale)", fontsize=11,
                    va="top", color="#555")  # fmt: skip
    axes[0][0].set_ylabel("Mean waiting (s / veh)")
    fig.legend(*axes[0][0].get_legend_handles_labels(), loc="upper center",
               bbox_to_anchor=(0.5, 0.94), ncol=3, frameon=False, fontsize=13)  # fmt: skip
    fig.suptitle("Webster at saturation flow 1500–1900 veh/h/lane (dashed line = assumed "
                 "1800)", fontweight="bold")  # fmt: skip
    fig.tight_layout(rect=(0, 0.03, 1, 0.88))
    return _save(fig, path, FOOT + "  Error bars: 95 % CI over 10 seeds.")


def forecast_example(times, actual, preds: dict, incident: tuple, path: Path, det: str) -> Path:
    fig, ax = plt.subplots(figsize=SIZE)
    ax.axvspan(incident[0], incident[1], color="#D55E00", alpha=0.15,
               label="Lane closure (injected)")  # fmt: skip
    ax.plot(times, actual, color="black", lw=2.6, label="Actual (simulated detector)")
    for m in ("naive", "ets", "gbm"):
        ax.plot(times, preds[m], color=MODEL_COLORS[m], lw=2,
                ls="-" if m == "gbm" else "--", label=f"{MODEL_NAMES[m]} forecast")  # fmt: skip
    ax.axhline(40, color="#555", lw=1, ls=":", label="Alert threshold 40 veh/km/lane")
    ax.set_ylabel("Density 15 min ahead (veh/km/lane)")
    ax.set_xlabel("Target time (forecast made 15 min earlier)")
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M"))
    ax.legend(loc="upper left", ncol=2)
    ax.grid(alpha=0.3)
    ax.set_title(f"15-min-ahead density forecast around an incident: detector {det}",
                 fontweight="bold")  # fmt: skip
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return _save(fig, path, "Placeholder fixture toy_corridor (simulated detectors): relative "
                 "results, not the real digital twin.")  # fmt: skip


def forecast_errors(pooled: dict, peak: dict, path: Path) -> Path:
    models = list(MODEL_NAMES)
    fig, axes = plt.subplots(1, 2, figsize=SIZE)
    for ax, (lab, d) in zip(
        axes, (("All test origins", pooled), ("Peak hours (07–10, 16–20)", peak)), strict=True
    ):
        x = np.arange(len(models))
        w = 0.38
        mae = [d[m]["MAE"] for m in models]
        rmse = [d[m]["RMSE"] for m in models]
        b1 = ax.bar(x - w / 2, mae, w, color=[MODEL_COLORS[m] for m in models],
                    edgecolor="black", label="MAE")  # fmt: skip
        b2 = ax.bar(x + w / 2, rmse, w, color=[MODEL_COLORS[m] for m in models],
                    edgecolor="black", hatch="//", alpha=0.6, label="RMSE")  # fmt: skip
        for bars in (b1, b2):
            for b in bars:
                ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{b.get_height():.2f}",
                        ha="center", va="bottom", fontsize=11)  # fmt: skip
        ax.set_xticks(x, [TICK_NAMES.get(m, MODEL_NAMES[m]) for m in models])
        ax.set_title(lab)
        ax.set_ylabel("Error (veh/km/lane)")
        ax.legend(handles=[Patch(facecolor="white", edgecolor="black", label="MAE"),
                           Patch(facecolor="white", edgecolor="black", hatch="//",
                                 label="RMSE")])  # fmt: skip
    fig.suptitle("15-min density forecast error by model (lower = better)", fontweight="bold")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    return _save(
        fig,
        path,
        "Placeholder fixture toy_corridor (simulated detectors, 1343 "
        "origins × 12 detectors): relative results, not the real digital twin.",
    )


def llm_chart(rows: list[dict], path: Path) -> Path:
    """rows: {'label', 'incident', 'ev', 'sensor', 'forecast' (or nan), 'first_pass', 'mean_s'}."""
    fig, axes = plt.subplots(1, 2, figsize=SIZE, gridspec_kw={"width_ratios": [2.2, 1]})
    metrics = [("incident", "Incident recall"), ("ev", "EV recall"),
               ("sensor", "Sensor-fault recall"), ("forecast", "Forecast-alert recall"),
               ("first_pass", "First-attempt pass rate")]  # fmt: skip
    pal = ["#7F7F7F", "#0072B2", "#56B4E9", "#E69F00", "#009E73"]
    x = np.arange(len(metrics))
    w = 0.8 / len(rows)
    for k, r in enumerate(rows):
        vals = [r.get(m, np.nan) for m, _ in metrics]
        bars = axes[0].bar(x + (k - (len(rows) - 1) / 2) * w, vals, w, color=pal[k % 5],
                           edgecolor="black", label=r["label"])  # fmt: skip
        for b, v in zip(bars, vals, strict=True):
            if v == v:
                axes[0].text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.2f}",
                             ha="center", va="bottom", fontsize=9, rotation=90)  # fmt: skip
    axes[0].axhline(0.9, color="black", ls="--", lw=1, label="acceptance: recall ≥ 0.9")
    axes[0].set_xticks(x, [m[1].replace(" ", "\n", 1) for m in metrics])
    axes[0].set_ylim(0, 1.18)
    axes[0].set_ylabel("Share (higher = better)")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center",
               bbox_to_anchor=(0.5, 0.945), ncol=3, frameon=False, fontsize=11)  # fmt: skip
    labs = [r["label"] for r in rows]
    axes[1].barh(labs, [r["mean_s"] for r in rows], color=pal[: len(rows)], edgecolor="black")
    for i, r in enumerate(rows):
        axes[1].text(r["mean_s"], i, f" {r['mean_s']:.1f} s", va="center", fontsize=12)
    axes[1].set_xlabel("Mean time per briefing (s)")
    axes[1].invert_yaxis()
    axes[1].margins(x=0.3)
    fig.suptitle("LLM briefings on 20 synthetic log scenarios (0 ungrounded items in every "
                 "final briefing)", fontweight="bold")  # fmt: skip
    fig.tight_layout(rect=(0, 0.03, 1, 0.85))
    return _save(fig, path, "Synthetic logs from the placeholder toy_corridor fixture: not the "
                 "real digital twin or real system logs.")  # fmt: skip


def to_dt(day0: datetime, bin_idx: np.ndarray, bin_min: int = 5) -> list[datetime]:
    return [day0 + timedelta(minutes=int(b) * bin_min) for b in bin_idx]
