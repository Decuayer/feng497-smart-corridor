"""REPORT.md, figures and tables of results v2.0, from the dict of `results_v2_0.build` alone.

Every sentence with a number is written from the data, so the text cannot disagree with it.
"""

# ruff: noqa: E501  (report prose)

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from corridor_ai.common.paths import REPO_ROOT
from corridor_ai.reporting.results_v1_0 import _save

NET = REPO_ROOT / "simulation" / "network" / "izmir_twin_v2" / "twin.net.xml.gz"

NAMES = {
    "b0": "B0 today's plans (assumed)", "b1": "B1 re-timed fixed plans", "b2": "B2 vehicle-actuated",
    "s1_cyclic": "S1 max-pressure, fixed order", "s1_acyclic": "S1 max-pressure",
    "s2_dqn": "S2 DQN (v1.0 method)", "s2_ippo": "S2 IPPO", "s3": "S3 congestion-aware MARL",
    "s3_no_hold": "S3 without hold", "s3_queue_reward": "S3 with queue reward",
    "s3_no_spillback": "S3 without spillback penalty", "s3_no_curriculum": "S3 without curriculum",
}  # fmt: skip
SUFFIX = {
    "six": "six pilots only",
    "corridor": "corridor only",
    "guard": "spillback guard",
    "gate": "gating",
}
MEASURES = {"bus_bays": "bus bays", "ban_left_cankaya": "no left turn at Çankaya",
            "street_package": "both street works"}  # fmt: skip
PILOTS = {"alsancak_station": "Alsancak Station", "lozan": "Lozan", "montro": "Montrö",
          "basmane": "Basmane", "cankaya": "Çankaya", "konak_pier": "Konak Pier"}  # fmt: skip
EV_SCENARIOS = {"pm_peak_100": "Evening", "am_peak_100": "Morning", "offpeak": "Off-peak"}
EV_VARIANTS = {"wave": "green wave", "none_yield": "drivers yield",
               "wave_yield": "green wave, drivers yield"}  # fmt: skip
GREY, BLUE, ORANGE, AQUA = "#8a94a6", "#257de0", "#f47230", "#00b894"
INK, MUTED = "#191919", "#666666"
LOS_COLOURS = {
    "A": "#e8f1fc",
    "B": "#cfe2f8",
    "C": "#a3c8f1",
    "D": "#6ea7e8",
    "E": "#2f78cc",
    "F": "#14457f",
}
STATUS = {"met": "met", "partial": "partial", "not_met": "**not met**", "pending": "pending"}
KEY = (
    "delay",
    "throughput",
    "route_ratio",
    "pilot_delay",
    "spillback",
    "side_street",
    "bus",
    "co2",
)


def measure_name(measure: str) -> str:
    return MEASURES.get(measure, measure.replace("_", " "))


def name(strategy: str) -> str:
    """`b1+gate|bus_bays` -> B1 re-timed fixed plans + gating + bus bays"""
    base, _, measure = strategy.partition("|")
    base, *extra = base.split("+")
    base, _, where = base.partition("@")
    parts = [NAMES.get(base, base) + (f" ({SUFFIX.get(where, where)})" if where else "")]
    parts += [SUFFIX.get(x, x) for x in extra]
    return " + ".join(parts + ([measure_name(measure)] if measure else []))


def num(x: float | None, digits: int | None = None) -> str:
    if x is None:
        return "–"
    if digits is None:
        digits = 0 if abs(x) >= 100 else 1 if abs(x) >= 10 else 2
    return f"{x:,.{digits}f}".replace("-", "−")


def signed(x: float, digits: int | None = None) -> str:
    return ("+" if x > 0 else "") + num(x, digits)


def change(c: dict[str, Any] | None) -> str:
    """−27 % ± 4; bold when the corrected test is clear."""
    if not c:
        return "–"
    if c["pct"] is None:
        return f"{num(c['diff'])} (absolute)"
    text = f"{signed(c['pct'], 1)} % ± {num(c['pct_ci95'], 1)}"
    return f"**{text}**" if c["verdict"] in ("better", "worse") else text


def p_text(p: float) -> str:
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


def md(head: list[str], rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(r) + " |" for r in (head, ["---"] * len(head), *rows))


def order(strats: dict[str, Any]) -> list[str]:
    return sorted(strats, key=lambda s: strats[s]["delay"]["mean"])


def shown(res: dict[str, Any], scenario: str) -> list[str]:
    """Baselines, package, package with all street works: the few that share one chart."""
    have = res["detail"].get(scenario, {})
    pkg = res["meta"]["package"]
    want = ["b0", "b1", pkg, f"{pkg}|street_package"]
    return [s for s in dict.fromkeys(want) if s in have]


def colour(res: dict[str, Any], s: str) -> str:
    return {"b0": GREY, "b1": ORANGE}.get(s, AQUA if "|" in s else BLUE)


# ------------------------------------------------------------------ figures
def figures(res: dict[str, Any], out: Path) -> dict[str, str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#cccccc", "text.color": INK,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK})  # fmt: skip
    cap: dict[str, str] = {}
    m = res["meta"]
    src = (f"Source: SUMO digital twin izmir_twin_v2 (simulation), {len(m['seeds'])} seeds "
           f"{m['seeds'][0]}–{m['seeds'][-1]}, 90 min after a 30-min warm-up. Whiskers: 95 % CI.")  # fmt: skip
    peaks = [s for s in (m["primary"], "am_peak_100") if s in res["strategies"]]

    def clean(ax, grid: str) -> None:
        ax.spines[["top", "right", "left" if grid == "x" else "bottom"]].set_visible(False)
        ax.grid(axis=grid, color="#e6e6e6", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)

    def forest(tab: dict[str, Any], stem: str, caption: str, key: str = "delay") -> None:
        sc = [s for s in peaks if s in tab]
        rows = [s for s in order(tab[sc[0]]) if s != "b0"][::-1]
        label = {"delay": "total delay", "throughput": "finished trips"}[key]
        fig, axes = plt.subplots(1, len(sc), figsize=(9.5, 1.3 + 0.32 * len(rows)), sharey=True,
                                 sharex=True, squeeze=False)  # fmt: skip
        for ax, s in zip(axes[0], sc, strict=True):
            for y, st in enumerate(rows):
                if not (c := tab[s].get(st, {}).get(key, {}).get("vs", {}).get("b0")):
                    continue
                mine = st.split("|")[0] == m["package"]
                ax.errorbar(c["pct"], y, xerr=c["pct_ci95"], fmt="o", ms=7, lw=2,
                            color=BLUE if mine else GREY)  # fmt: skip
                ax.annotate(f"{c['pct']:+.0f} %".replace("-", "−"), (c["pct"], y), (0, 7),
                            textcoords="offset points", ha="center", fontsize=8)  # fmt: skip
            ax.axvline(0, color=MUTED, lw=1)
            ax.set_title(res["scenario_names"][s], fontsize=9, loc="left", color=INK)
            ax.set_xlabel(f"{label}, change against B0 (%)")
            ax.set_ylim(-0.6, len(rows) - 0.2)
            clean(ax, "x")
        axes[0][0].set_yticks(range(len(rows)), [name(r) for r in rows])
        _save(fig, out, stem, caption + " Blue: the recommended signal strategy. " + src, cap)

    forest(res["strategies"], "delay_vs_b0", "Total delay of every strategy against today's plans.")
    forest(res["strategies"], "throughput_vs_b0",
           "Finished trips per hour of every strategy against today's plans (more is better), "
           "in the order of the delay chart.", "throughput")  # fmt: skip
    if res["measures"]:
        forest(res["measures"], "measures_vs_b0",
               "Signals and street works: total delay against B0 on today's streets.")  # fmt: skip

    # vehicles in the network over time
    sc = [s for s in peaks if s in res["detail"]]
    fig, axes = plt.subplots(1, len(sc), figsize=(9.5, 3.4), sharey=True, squeeze=False)
    for ax, s in zip(axes[0], sc, strict=True):
        for st in shown(res, s):
            pts = res["detail"][s][st]["mfd"]
            ax.plot(
                [p[0] / 60 for p in pts],
                [p[1] for p in pts],
                lw=2,
                color=colour(res, st),
                label=name(st),
            )
        ax.axhline(m["critical_vehicles"], color=MUTED, lw=1, ls="--")
        ax.annotate("critical load", (0, m["critical_vehicles"]), (4, 3), fontsize=8,
                    xycoords=("axes fraction", "data"), textcoords="offset points", color=MUTED)  # fmt: skip
        ax.set_title(res["scenario_names"][s], fontsize=9, loc="left")
        ax.set_xlabel("minute of the run (warm-up ends at 30)")
        ax.set_ylim(0, None)
        clean(ax, "y")
    axes[0][0].set_ylabel("vehicles in the network")
    axes[0][0].legend(frameon=False, fontsize=8, loc="lower right")
    _save(fig, out, "accumulation", "Vehicles in the network. Above the dashed line the network lets "
          "fewer vehicles through. " + src.replace(" Whiskers: 95 % CI.", " Mean of the seeds."), cap)  # fmt: skip

    # level of service
    for s in sc:
        strats = shown(res, s)
        pilots = list(res["detail"][s]["b0"]["pilots"])
        fig, ax = plt.subplots(figsize=(8.5, 0.9 + 0.42 * len(strats)))
        for y, st in enumerate(strats[::-1]):
            for x, p in enumerate(pilots):
                v = res["detail"][s][st]["pilots"][p]
                ax.add_patch(
                    plt.Rectangle(
                        (x + 0.02, y + 0.04), 0.96, 0.92, color=LOS_COLOURS.get(v["los"], "#eee")
                    )
                )
                ax.text(x + 0.5, y + 0.5, f"{v['los']}  {v['delay_s']:.0f} s", ha="center", va="center",
                        color="white" if v["los"] in "EF" else INK)  # fmt: skip
        ax.set_xlim(0, len(pilots))
        ax.set_ylim(0, len(strats))
        ax.set_xticks([i + 0.5 for i in range(len(pilots))], [PILOTS.get(p, p) for p in pilots])
        ax.set_yticks([i + 0.5 for i in range(len(strats))], [name(x) for x in strats[::-1]])
        ax.xaxis.tick_top()
        ax.tick_params(length=0)
        ax.spines[:].set_visible(False)
        _save(fig, out, f"los_{s}", f"Control delay per vehicle and level of service (HCM, A best, F worst) "
              f"at the six pilots, peak hour of {s}. " + src.replace(" Whiskers: 95 % CI.", " Mean of the seeds."), cap)  # fmt: skip

    # named routes, primary scenario
    s = m["primary"]
    strats = shown(res, s)
    routes = list(res["detail"][s]["b0"]["routes"])
    fig, ax = plt.subplots(figsize=(9, 0.8 + 0.62 * len(routes)))
    h = 0.8 / len(strats)
    for i, st in enumerate(strats):
        ys = [r + (i - (len(strats) - 1) / 2) * h for r in range(len(routes))]
        ax.barh(ys, [res["detail"][s][st]["routes"].get(r, {}).get("mean_s", 0) / 60 for r in routes],
                h * 0.88, color=colour(res, st), label=name(st))  # fmt: skip
    for y, r in enumerate(routes):
        free = res["detail"][s]["b0"]["routes"][r]["free_s"] / 60
        ax.plot(
            [free, free],
            [y - 0.44, y + 0.44],
            color=INK,
            lw=1.5,
            label="free flow" if y == 0 else None,
        )
    ax.set_yticks(range(len(routes)), [res["route_names"].get(r, r) for r in routes])
    ax.invert_yaxis()
    ax.set_xlabel("travel time (min)")
    clean(ax, "x")
    ax.legend(ncols=3, frameon=False, fontsize=8, loc="lower center", bbox_to_anchor=(0.3, 1.0))
    _save(fig, out, "routes", f"Travel time on the named routes, {s}. " + src.replace(" Whiskers: 95 % CI.", " Mean of the seeds."), cap)  # fmt: skip

    spillback_map(res, out, cap, src.replace(" Whiskers: 95 % CI.", " Mean of the seeds."))

    if rob := res["robustness"]:
        fig, axes = plt.subplots(1, 2, figsize=(9.5, 1.2 + 0.32 * len(rob)), sharey=True)
        for ax, ref, title in zip(
            axes, ("vs_b0", "vs_b1"), ("against B0", "against B1"), strict=True
        ):
            for y, e in enumerate(rob[::-1]):
                ax.errorbar(
                    e[ref]["pct"], y, xerr=e[ref]["pct_ci95"], fmt="o", ms=7, lw=2, color=BLUE
                )
            ax.axvline(0, color=MUTED, lw=1)
            ax.set_xlabel(f"total delay {title} (%)")
            clean(ax, "x")
        axes[0].set_yticks(range(len(rob)), [case_name(e["case"]) for e in rob[::-1]])
        _save(fig, out, "robustness", f"{name(m['package'])} under disturbed conditions, {m['primary']}. " + src, cap)  # fmt: skip

    if ev := res["emergency"]:
        fig, ax = plt.subplots(figsize=(8.5, 1.1 + 0.36 * len(ev)))
        for y, e in enumerate(ev[::-1]):
            ax.barh(
                y, e["change"]["pct"], 0.6, xerr=e["change"]["pct_ci95"], color=BLUE, ecolor=INK
            )
            ax.plot(
                [e["ceiling_pct"]] * 2,
                [y - 0.38, y + 0.38],
                color=INK,
                lw=2,
                label="ceiling" if y == 0 else None,
            )
        ax.axvline(-50, color=MUTED, ls="--", lw=1, label="proposal target (−50 %)")
        ax.set_yticks(
            range(len(ev)),
            [ev_name(e) for e in ev[::-1]],
        )
        ax.set_xlabel("ambulance travel time against no priority (%)")
        clean(ax, "x")
        ax.legend(frameon=False, fontsize=8, ncols=2, loc="lower center", bbox_to_anchor=(0.5, 1.0))
        _save(fig, out, "green_wave", "Emergency green wave. The ceiling is the same trip on nearly empty streets with every "
              "light already green; 'yield' assumes that drivers make way. " + src, cap)  # fmt: skip
    return cap


def ev_name(e: dict[str, Any]) -> str:
    base = e["strategy"].split("_")[0].upper()
    scen = EV_SCENARIOS.get(e["scenario"], e["scenario"])
    return f"{scen}, {base}: {EV_VARIANTS.get(e['variant'], e['variant'])}"


def spillback_map(res: dict[str, Any], out: Path, cap: dict[str, str], src: str) -> None:
    """Where green is blocked by a full street: one map per strategy, circle area = minutes."""
    import matplotlib.pyplot as plt
    import sumolib

    prim = res["meta"]["primary"]
    data = res["detail"][prim]
    strats = [s for s in shown(res, prim) if data[s]["spillback_min_by_light"]]
    if not strats:
        return
    net = sumolib.net.readNet(str(NET))
    where = {  # a light's place: the stop line of its first approach
        t.getID(): min(t.getEdges(), key=lambda e: e.getID()).getToNode().getCoord()
        for t in net.getTrafficLights()
    }
    fig, axes = plt.subplots(1, len(strats), figsize=(3.1 * len(strats), 3.9), squeeze=False)
    for ax, st in zip(axes[0], strats, strict=True):
        for e in net.getEdges():
            main = any(k in e.getType() for k in ("trunk", "primary", "secondary"))
            ax.plot(*zip(*e.getShape(), strict=True), color="#c4c9d1" if main else "#e9ebee",
                    lw=1.1 if main else 0.5, zorder=1, rasterized=True)  # fmt: skip
        spots = data[st]["spillback_min_by_light"]
        xy = [where[k] for k in spots]
        ax.scatter([p[0] for p in xy], [p[1] for p in xy], s=[7 * v for v in spots.values()],
                   color=colour(res, st), alpha=0.75, edgecolor="white", lw=0.8, zorder=2)  # fmt: skip
        ax.set_title(
            f"{name(st)}\n{sum(spots.values()) / 60:.1f} h in total", fontsize=8, loc="left"
        )
        ax.set_aspect("equal")
        ax.axis("off")
    _save(fig, out, "spillback_map", f"Green time blocked by a full street, per light, {prim}. "
          "The circle area is the time. " + src, cap)  # fmt: skip


def case_name(case: str) -> str:
    if case.startswith("demand"):
        return f"demand {case.removeprefix('demand')} %"
    return {"dropout10": "10 % of the detectors dead", "dropout30": "30 % of the detectors dead",
            "noise20": "counts ±20 % noisy", "bias30": "counts off by up to ±30 % per lane",
            "link_loss": "central link lost in mid-peak"}.get(case, case)  # fmt: skip


# ------------------------------------------------------------------ tables
def tables(res: dict[str, Any], out: Path) -> list[str]:
    """Every metric of every strategy and scenario, long format."""
    out.mkdir(parents=True, exist_ok=True)
    done = []
    for part in ("strategies", "measures"):
        if not res[part]:
            continue
        with (out / f"{part}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["scenario", "strategy", "metric", "unit", "n", "mean", "ci95"]
                       + [f"{b}_{k}" for b in ("vs_b0", "vs_b1")
                          for k in ("diff", "ci95", "pct", "effect_dz", "p", "p_holm", "p_sign_flip", "verdict")])  # fmt: skip
            for scen, strats in res[part].items():
                for st, ms in strats.items():
                    for k, v in ms.items():
                        row = [scen, st, k, res["metrics"][k]["unit"], v["n"], v["mean"], v["ci95"]]
                        for b in ("b0", "b1"):
                            c = v["vs"].get(b, {})
                            row += [
                                c.get(x, "")
                                for x in (
                                    "diff",
                                    "ci95",
                                    "pct",
                                    "effect_dz",
                                    "p",
                                    "p_holm",
                                    "p_sign_flip",
                                    "verdict",
                                )
                            ]
                        w.writerow([f"{x:.6g}" if isinstance(x, float) else x for x in row])
        done.append(f"{part}.csv")
    with (out / "los_approaches.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(
            [
                "scenario",
                "strategy",
                "pilot",
                "approach_edge",
                "street",
                "vehicles_per_run",
                "delay_s",
                "los",
            ]
        )
        for scen, strats in res["detail"].items():
            for st, d in strats.items():
                for p, v in d["pilots"].items():
                    for e, a in v["approaches"].items():
                        w.writerow(
                            [
                                scen,
                                st,
                                p,
                                e,
                                a["street"],
                                f"{a['vehicles']:.0f}",
                                f"{a['delay_s']:.1f}",
                                a["los"],
                            ]
                        )
    return [*done, "los_approaches.csv"]


# ------------------------------------------------------------------ text
def main_table(res: dict[str, Any], tab: dict[str, Any], scen: str) -> str:
    rows = []
    for st in order(tab[scen]):
        d = tab[scen][st]
        rows.append([name(st), f"{num(d['delay']['mean'], 0)} ± {num(d['delay']['ci95'], 0)}",
                     change(d["delay"]["vs"].get("b0")), change(d["delay"]["vs"].get("b1")),
                     num(d["throughput"]["mean"], 0), num(d["route_ratio"]["mean"], 2),
                     num(d["pilot_delay"]["mean"], 0), num(d["spillback"]["mean"], 1),
                     num(d["side_street"]["mean"], 0), num(d["co2"]["mean"], 0)])  # fmt: skip
    return md(["Strategy", "Total delay (veh-h)", "vs B0", "vs B1", "Finished trips/h", "Route time / free flow",
               "Delay at pilots (s)", "Blocked greens (h)", "Side streets p95 (s)", "CO₂ (g/km)"], rows)  # fmt: skip


def worse_rows(res: dict[str, Any], st: str, tab: dict[str, Any]) -> list[str]:
    """Everything in which the strategy is clearly worse than B0 or B1."""
    out = []
    for scen, strats in tab.items():
        for k, v in strats.get(st, {}).items():
            for b, c in v["vs"].items():
                if c["verdict"] == "worse":
                    out.append(
                        f"{res['metrics'][k]['label']}, {scen}, against {b.upper()}: {change(c)}"
                    )
    return out


def report(res: dict[str, Any], cap: dict[str, str], csvs: list[str], extra: str = "") -> str:
    m, pkg, prim = res["meta"], res["meta"]["package"], res["meta"]["primary"]
    tab, meas = res["strategies"], res["measures"]
    c0, c1 = (tab[prim][pkg]["delay"]["vs"].get(b) for b in ("b0", "b1"))
    full = [s for s in meas.get(prim, {}) if s.startswith(f"{pkg}|")]
    L: list[str] = [f"# {m['title']}", "", f"**Simulation only.** {m['source']}. {m['runs']} runs, "
                    f"{len(m['seeds'])} held-out seeds ({m['seeds'][0]}–{m['seeds'][-1]}), registered plan: "
                    "[evaluation_plan.md](../../../docs/congestion/evaluation_plan.md). ± is a 95 % confidence "
                    "interval. **Bold** changes are clear after Holm's correction (p < 0.05).", ""]  # fmt: skip
    L += ["## Executive summary", "",
          f"- **Recommended signal strategy: {name(pkg)}.** In the evening peak at 100 % of the estimated demand it changes "
          f"the total delay by {change(c0)} against today's assumed plans"
          + (f" and by {change(c1)} against re-timed fixed plans" if c1 else "") + "."]  # fmt: skip
    for s in full:
        L.append(f"- **With {measure_name(s.split('|')[1])} added:** "
                 f"{change(meas[prim][s]['delay']['vs']['b0'])} against B0.")  # fmt: skip
    if b1 := tab[prim].get("b1"):
        L.append(f"- **Better fixed plans alone (B1):** {change(b1['delay']['vs']['b0'])}.")
    if am := tab.get("am_peak_100", {}).get(pkg, {}).get("delay", {}).get("vs"):
        L.append(f"- **Morning peak:** {change(am.get('b0'))} against B0 and {change(am.get('b1'))} against B1. "
                 "Changes that are not bold are not clear.")  # fmt: skip
    dead = [f"{change(e['vs_b0'])} with {case_name(e['case'])}" for e in res["robustness"]
            if e["case"].startswith("dropout")]  # fmt: skip
    if dead:
        L.append(f"- **It needs working detectors:** {' and '.join(dead)}, against B0.")
    waves = [e for e in res["emergency"] if e["scenario"] == prim and e["variant"] == "wave"]
    L += [f"- **Ambulance, green wave on {name(e['strategy'])}:** {change(e['change'])}; that is "
          f"{num(e['share_of_ceiling_pct'], 0)} % of what is possible on these streets ({num(e['ceiling_pct'], 0)} %)."
          for e in waves]  # fmt: skip
    bad = worse_rows(res, pkg, tab)
    L.append(f"- **The price:** {len(bad)} results are clearly worse than a baseline; they are listed below."
             if bad else "- No result of the package is clearly worse than a baseline.")  # fmt: skip
    safe = next(r for r in res["scorecard"] if r["kpi"] == "Signal safety violations")
    L += [f"- **Signal safety violations: {num(safe['measured'], 0)}** in {m['runs']} runs.",
          "- Signals do not create capacity. They decide who waits and prevent blocked junctions; demand above "
          "capacity stays a queue.", ""]  # fmt: skip

    L += ["## Scorecard against the proposal", ""]
    rows = []
    for r in res["scorecard"]:
        value = (f"{signed(r['measured_pct'], 1)} % ± {num(r['ci95_pct'], 1)}" if "measured_pct" in r
                 else r["measured_text"] if "measured_text" in r
                 else num(r["measured"], 0) if "measured" in r else f"pending: {r.get('owner')}")  # fmt: skip
        more = "; ".join(f"{measure_name(w['package'].split('|')[-1])}: {signed(w['measured_pct'], 1)} % ± {num(w['ci95_pct'], 1)} ({STATUS[w['status']]})"
                         for w in r.get("with_measures", [])) or "–"  # fmt: skip
        rows.append(
            [r["kpi"], r["target"], value, STATUS[r["status"]], more, r.get("conditions", "–")]
        )
    L += [md(["KPI", "Target", "Signals alone", "Status", "With street works", "Conditions"], rows), "",
          "*Met* = the target change is reached and clear; *partial* = clear, in the right direction, below the target. "
          "The proposal's absolute values (24.5 min, 85 s, 185 g/km) were assumptions; the relative change is compared.", ""]  # fmt: skip

    def fig(stem: str) -> list[str]:
        if stem not in cap:
            return []
        return [f"![{stem.replace('_', ' ')}](figures/{stem}.png)", "", f"*{cap[stem]}*", ""]

    L += ["## All strategies, evening and morning peak", ""]
    L += fig("delay_vs_b0") + fig("throughput_vs_b0")
    for scen in [s for s in (prim, "am_peak_100") if s in tab]:
        L += [f"### {res['scenario_names'][scen]}", "", main_table(res, tab, scen), ""]
    others = [s for s in tab if s not in (prim, "am_peak_100")]
    if others:
        strats = [s for s in order(tab[prim]) if any(s in tab[o] for o in others) and s != "b0"]
        L += ["### Other scenarios: total delay against B0", "",
              md(["Strategy", *(res["scenario_names"][o] for o in others)],
                 [[name(s), *(change(tab[o].get(s, {}).get("delay", {}).get("vs", {}).get("b0")) for o in others)]
                  for s in strats]), ""]  # fmt: skip
    L += ["## Street works", ""] + fig("measures_vs_b0") if meas else []
    for scen in meas:
        L += [f"### {res['scenario_names'][scen]}", "", main_table(res, meas, scen), ""]
    L += ["## Network, routes and intersections", ""]
    for stem in ("accumulation", "spillback_map", "routes", f"los_{prim}", "los_am_peak_100"):
        L += fig(stem)
    L += ["## What gets worse with the package", ""]
    L += [f"- {x}" for x in bad] or ["Nothing clearly."]
    for s in full:
        if also := worse_rows(res, s, meas):
            L += ["", f"With {measure_name(s.split('|')[1])}:", "", *(f"- {x}" for x in also)]
    L.append("")
    if abl := res.get("ablations"):
        L += ["## Ablations: one change at a time", "",
              f"Total delay, {res['scenario_names'][prim].lower()}. A positive change means that the change makes it worse.", "",
              md(["Strategy", "Changed", "Total delay against it", "p (Holm)"],
                 [[name(e["full"]), e["change"], change(e["vs_full"]), p_text(e["vs_full"]["p_holm"])] for e in abl]), ""]  # fmt: skip
    if (u := res.get("untouched_seeds")) and u["changes"]:
        left = ", ".join(map(str, u["left_out"]))
        L += [f"## The primary result without seeds {left}", "",
              f"An earlier camera scenario had already run on seeds {left} (see the plan). Without them, the total delay "
              f"on {u['changes'][0]['n']} seeds changes as follows; p is not corrected.", "",
              md(["Strategy", "Against", "Total delay", "p"],
                 [[name(c["strategy"]), name(c["against"]), f"{num(c['pct'], 1)} % ± {num(c['pct_ci95'], 1)}",
                   p_text(c["p"])] for c in u["changes"]]), ""]  # fmt: skip
    if rob := res["robustness"]:
        L += ["## Robustness of the package", "", *fig("robustness"),
              md(["Case", "vs B0", "vs B1", "vs itself undisturbed"],
                 [[case_name(e["case"]), change(e["vs_b0"]), change(e["vs_b1"]), change(e["vs_normal"])] for e in rob]), ""]  # fmt: skip
    if ev := res["emergency"]:
        L += ["## Emergency vehicles", "", *fig("green_wave"),
              md(["Scenario", "Signals", "Variant", "Without (s)", "With (s)", "Change", "Ceiling", "Share of ceiling", "≥ 50 %?", "Not arrived"],
                 [[e["scenario"], name(e["strategy"]), EV_VARIANTS.get(e["variant"], e["variant"]), num(e["base_s"], 0), num(e["time_s"], 0),
                   change(e["change"]), f"{num(e['ceiling_pct'], 0)} %", f"{num(e['share_of_ceiling_pct'], 0)} %",
                   "yes" if e["target_met"] else "no", str(e["not_arrived"])] for e in ev]), "",
              "`yield` variants assume that drivers make way (ASSUMPTION) and have their own ceiling.", ""]  # fmt: skip
    if extra:
        L += [extra.strip(), ""]
    L += ["## Full data", "", "`results.json`, " + ", ".join(f"`tables/{c}`" for c in csvs)
          + ". Every metric has its mean, interval, effect size, p-values and verdict against B0 and B1.", ""]  # fmt: skip
    return "\n".join(L)


def write(res: dict[str, Any], out: Path) -> None:
    """`NOTES.md` next to the report holds the hand-written parts: limitations, changes since v1.0."""
    cap = figures(res, out / "figures")
    (out / "figures" / "captions.json").write_text(
        json.dumps(cap, indent=1, ensure_ascii=False), "utf-8"
    )
    csvs = tables(res, out / "tables")
    notes = out / "NOTES.md"
    extra = notes.read_text("utf-8") if notes.exists() else ""
    (out / "REPORT.md").write_text(report(res, cap, csvs, extra), "utf-8")
