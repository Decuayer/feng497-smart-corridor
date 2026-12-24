"""Figures of results v3.0 in English (report) and Turkish (slides), from the dict of
`results_v3_0.build` alone."""

# ruff: noqa: E501  (captions)

from __future__ import annotations

from pathlib import Path
from typing import Any

GREY, BLUE, ORANGE, RED = "#8a94a6", "#257de0", "#f47230", "#c0392b"
INK, MUTED = "#191919", "#666666"
VARIANT = {"en": {"wave": "v2.0", "tuned": "tuned", "tuned_fast": "tuned, fastest route"},
           "tr": {"wave": "v2.0", "tuned": "ayarlı", "tuned_fast": "ayarlı, en hızlı yol"}}  # fmt: skip
COLOUR = {"b1": ORANGE, "s1_acyclic": BLUE, "s1_fair": "#00a884", "s3_select": "#7a5cc7"}
TEXT: dict[str, dict[str, Any]] = {
    "en": {
        "strategies": {"b1": "B1 re-timed plans", "s1_acyclic": "S1 max-pressure",
                       "s1_fair": "S1-fair", "s3_select": "S3-select (learned)"},
        "scenarios": {"am_peak_100": "Morning peak", "pm_normal": "Evening peak",
                      "am_peak_100_planfree": "Morning, other demand build",
                      "pm_peak_100_planfree": "Overload, other demand build",
                      "pm_peak_100": "Evening overload", "pm_peak_110": "Evening overload +10 %",
                      "pm_incident": "Overload with incident", "offpeak": "Off-peak"},
        "metrics": {"delay": "Total delay", "side_street": "Slowest side streets",
                    "pilot_delay": "Wait at the six pilots", "co2": "CO₂ per km",
                    "fuel": "Fuel per km"},
        "axis": "change against today's plans (%)", "ev_none": "without", "ev_wave": "with green wave",
        "ev_axis": "ambulance travel time (s)", "possible": "possible at best",
        "source": "Source: SUMO digital twin izmir_twin_v2 (simulation), seeds {}–{}. "
                  "Whiskers: 95 % CI. Hollow: no clear difference after Holm's correction.",
        "caps": ("What each strategy changes in the two peaks.",
                 "Total delay in every scenario of the plan.",
                 "The same ambulance trips with and without the green wave, on the same route."),
    },
    "tr": {
        "strategies": {"b1": "B1 yeniden ayarlı planlar", "s1_acyclic": "S1 max-pressure",
                       "s1_fair": "S1-adil", "s3_select": "S3-seçim (öğrenen)"},
        "scenarios": {"am_peak_100": "Sabah zirvesi", "pm_normal": "Akşam zirvesi",
                      "am_peak_100_planfree": "Sabah, başka talep kurulumu",
                      "pm_peak_100_planfree": "Aşırı yük, başka talep kurulumu",
                      "pm_peak_100": "Akşam aşırı yükü", "pm_peak_110": "Aşırı yük +%10",
                      "pm_incident": "Aşırı yük ve kaza", "offpeak": "Zirve dışı"},
        "metrics": {"delay": "Toplam gecikme", "side_street": "En yavaş yan sokaklar",
                    "pilot_delay": "Altı pilotta bekleme", "co2": "CO₂ (km başına)",
                    "fuel": "Yakıt (km başına)"},
        "axis": "bugünkü planlara göre değişim (%)", "ev_none": "yeşil dalga yok",
        "ev_wave": "yeşil dalga var", "ev_axis": "ambulansın yolculuk süresi (s)",
        "possible": "en iyi olası",
        "source": "Kaynak: SUMO dijital ikizi izmir_twin_v2 (simülasyon), tohum {}–{}. "
                  "Çizgiler: %95 güven aralığı. İçi boş: Holm düzeltmesinden sonra belirgin fark yok.",
        "caps": ("Her strateji iki zirvede neyi değiştiriyor.",
                 "Plandaki her senaryoda toplam gecikme.",
                 "Aynı ambulans yolculukları, aynı yolda, yeşil dalgayla ve onsuz."),
    },
}  # fmt: skip


def percent(v: float, lang: str) -> str:
    text = f"{abs(v):.0f}"
    sign = "" if text == "0" else "+" if v > 0 else "−"
    return f"{sign}%{text}" if lang == "tr" else f"{sign}{text} %"


def figures(res: dict[str, Any], out: Path, lang: str = "en") -> dict[str, str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from corridor_ai.reporting.results_v1_0 import _save

    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9.5, "axes.edgecolor": "#cccccc", "text.color": INK,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK})  # fmt: skip
    t, cap, vs = TEXT[lang], {}, res["vs_b0"]
    src = " " + t["source"].format(res["meta"]["seeds"][0], res["meta"]["seeds"][-1])
    primary = res["meta"]["primary"]
    tail = "" if lang == "en" else "_tr"
    strategies = [s for s in COLOUR if s in vs["delay"][primary[0]]]

    def dot(ax, c: dict[str, Any], y: float, colour: str) -> None:
        clear = c["verdict"] in ("better", "worse")
        ax.errorbar(c["pct"], y, xerr=c["pct_ci95"], fmt="o", ms=7, lw=2, color=colour,
                    mfc=colour if clear else "white", mew=1.8)  # fmt: skip
        ax.annotate(percent(c["pct"], lang), (c["pct"], y), (0, 8), textcoords="offset points",
                    ha="center", fontsize=8)  # fmt: skip

    def clean(ax) -> None:
        ax.axvline(0, color=MUTED, lw=1)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.grid(axis="x", color="#e6e6e6", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)

    # 1. gain and price, one column per metric (every column has its own scale)
    keys = list(t["metrics"])
    fig, axes = plt.subplots(len(primary), len(keys), figsize=(12.5, 2.35 * len(primary) + 0.5),
                             sharey=True, sharex="col", squeeze=False)  # fmt: skip
    for row, sc in zip(axes, primary, strict=True):
        for ax, k in zip(row, keys, strict=True):
            for y, st in enumerate(reversed(strategies)):
                dot(ax, vs[k][sc][st], y, COLOUR[st])
            ax.set_ylim(-0.5, len(strategies) - 0.3)
            clean(ax)
            ax.margins(x=0.18)
            if sc == primary[0]:
                ax.set_title(t["metrics"][k], fontsize=10, loc="left")
        row[0].set_yticks(range(len(strategies)), [t["strategies"][s] for s in strategies[::-1]])
        row[0].set_ylabel(t["scenarios"][sc], fontsize=10, color=INK)
    fig.supxlabel(t["axis"], fontsize=9.5, color=MUTED)
    _save(fig, out, f"v3_0_gain_and_price{tail}", t["caps"][0] + src, cap)

    # 2. delay in every scenario
    scenarios = [s for s in t["scenarios"] if s in vs["delay"]]
    fig, axes = plt.subplots(1, len(strategies), figsize=(12.5, 0.9 + 0.44 * len(scenarios)),
                             sharey=True, sharex=True, squeeze=False)  # fmt: skip
    for ax, st in zip(axes[0], strategies, strict=True):
        for y, sc in enumerate(reversed(scenarios)):
            dot(ax, vs["delay"][sc][st], y, COLOUR[st])
        ax.set_title(t["strategies"][st], fontsize=10, loc="left")
        ax.set_ylim(-0.5, len(scenarios) - 0.3)
        clean(ax)
    axes[0][0].set_yticks(range(len(scenarios)), [t["scenarios"][s] for s in scenarios[::-1]])
    fig.supxlabel(f"{t['metrics']['delay']}, {t['axis']}", fontsize=9.5, color=MUTED)
    _save(fig, out, f"v3_0_scenarios{tail}", t["caps"][1] + src, cap)

    # 3. ambulance: from the time without to the time with the wave, and the best possible
    waves = [e for e in res["emergency"] if e["strategy"] == "b0"]
    if waves:
        fig, ax = plt.subplots(figsize=(9, 1.2 + 0.6 * len(waves)))
        for y, e in enumerate(reversed(waves)):
            best = e["base_s"] * (1 + e["ceiling_pct"] / 100)
            ax.plot([e["time_s"], e["base_s"]], [y, y], color="#cfd6e0", lw=6, zorder=1)
            ax.scatter(e["base_s"], y, s=70, color=GREY, zorder=3, label=t["ev_none"])
            ax.scatter(e["time_s"], y, s=70, color=BLUE, zorder=3, label=t["ev_wave"])
            ax.plot([best, best], [y - 0.24, y + 0.24], color=RED, lw=2, label=t["possible"])
            ax.annotate(percent(e["change"]["pct"], lang), ((e["time_s"] + e["base_s"]) / 2, y),
                        (0, 7), textcoords="offset points", ha="center", fontsize=9)  # fmt: skip
        ax.set_yticks(range(len(waves)), [f"{t['scenarios'].get(e['scenario'], e['scenario'])}"
                                          f" · {VARIANT[lang].get(e['variant'], e['variant'])}" for e in waves[::-1]])  # fmt: skip
        ax.set_xlim(0, None)
        ax.set_ylim(-0.5, len(waves) - 0.3)
        clean(ax)
        ax.set_xlabel(t["ev_axis"])
        handles, labels = ax.get_legend_handles_labels()
        ax.legend(handles[:3], labels[:3], frameon=False, ncols=3, fontsize=9,
                  loc="lower left", bbox_to_anchor=(0, 1.0))  # fmt: skip
        _save(fig, out, f"v3_0_ambulance{tail}", t["caps"][2] + src, cap)
    return cap
