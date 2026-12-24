"""Results of the further pilot areas for the dashboard and the app (SIMULATION output).

    python -m corridor_ai.reporting.areas AREA_ID=RUNS_DIR [AREA_ID=RUNS_DIR ...]

RUNS_DIR holds the `runs.jsonl` of `corridor_ai.congestion.evaluate`. Writes
shared/contracts/registry/area_results.json: means and paired differences against B0 with a 95 %
confidence interval (t distribution over the seeds). It also draws presentation/figures/areas_vs_b0.
"""

from __future__ import annotations

import json
import math
import statistics as st
import sys
from pathlib import Path
from typing import Any

import yaml
from scipy.stats import t as student

from corridor_ai.common.paths import CONTRACTS_DIR, REPO_ROOT

OUT = CONTRACTS_DIR / "registry" / "area_results.json"
KPIS = {
    "total_delay_veh_h": lambda r: r["total_delay_veh_h"],
    "side_street_delay_p95_s": lambda r: r["side_street_delay_p95_s"],
    "pilot_delay_s": lambda r: st.mean(p["delay_s"] for p in r["pilots"].values()),
    "network_speed_kmh": lambda r: r["network_speed_kmh"],
}


def half_width(xs: list[float]) -> float:
    """Half of the 95 % confidence interval of the mean."""
    return float(student.ppf(0.975, len(xs) - 1)) * st.stdev(xs) / len(xs) ** 0.5


def summarise(rows: list[dict[str, Any]], baseline: str = "b0") -> dict[str, Any]:
    """scenario -> strategy -> KPIs. Every strategy must have run on the seeds of the baseline."""
    runs = {(r["scenario"], r["strategy"], r["seed"]): r for r in rows if "error" not in r}
    out: dict[str, Any] = {}
    for scenario in dict.fromkeys(k[0] for k in runs):
        seeds = sorted(s for sc, st_, s in runs if (sc, st_) == (scenario, baseline))
        for strategy in dict.fromkeys(k[1] for k in runs if k[0] == scenario):
            if sorted(s for sc, st_, s in runs if (sc, st_) == (scenario, strategy)) != seeds:
                raise ValueError(f"{scenario}/{strategy}: not the seeds of {baseline}")
            mine = [runs[scenario, strategy, s] for s in seeds]
            base = [runs[scenario, baseline, s] for s in seeds]
            item: dict[str, Any] = {
                "teleports": round(sum(r["teleports"] for r in mine)),
                "safety_violations": round(sum(r["safety_violations"] for r in mine)),
            }
            for name, get in KPIS.items():
                a, b = [get(r) for r in mine], [get(r) for r in base]
                if not all(map(math.isfinite, a + b)):
                    item[name] = None  # e.g. an hour without any side street vehicle
                    continue
                item[name] = {"mean": round(st.mean(a), 1), "ci95": round(half_width(a), 1)}
                if strategy != baseline:
                    d = [x - y for x, y in zip(a, b, strict=True)]
                    m = st.mean(b)
                    item[name]["change_pct"] = round(100 * st.mean(d) / m, 1)
                    item[name]["change_ci95_pct"] = round(100 * half_width(d) / m, 1)
            out.setdefault(scenario, {})[strategy] = item
        out[scenario] = {"seeds": seeds, "strategies": out[scenario]}
    return out


LABELS = {"b1": "B1 yeniden ayarlı planlar", "s1_acyclic": "S1 max-pressure", "s1_fair": "S1-adil"}
HOURS = {"am_peak_100": "Sabah zirvesi", "pm_peak_100": "Akşam aşırı yükü"}


def figure(data: dict[str, Any], names: dict[str, str], out: Path) -> None:
    """Change of the total delay per area, both hours (Turkish, for the slides)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from corridor_ai.reporting.results_v1_0 import _save
    from corridor_ai.reporting.results_v3_0_figures import COLOUR, percent

    areas = [a for a in names if a in data["areas"]]
    fig, axes = plt.subplots(1, len(areas), figsize=(11, 3.6), sharey=True, squeeze=False)
    rows = [(h, s) for h in HOURS for s in LABELS]
    for ax, area in zip(axes[0], areas, strict=True):
        for y, (hour, strategy) in enumerate(reversed(rows)):
            c = data["areas"][area]["scenarios"][hour]["strategies"][strategy]["total_delay_veh_h"]
            pct, ci = c["change_pct"], c["change_ci95_pct"]
            clear = abs(pct) > ci
            ax.errorbar(pct, y, xerr=ci, fmt="o", ms=7, lw=2, color=COLOUR[strategy], mew=1.8,
                        mfc=COLOUR[strategy] if clear else "white")  # fmt: skip
            ax.annotate(percent(pct, "tr"), (pct, y), (0, 8), textcoords="offset points",
                        ha="center", fontsize=8.5)  # fmt: skip
        ax.axvline(0, color="#666666", lw=1)
        ax.axhline(len(LABELS) - 0.5, color="#e6e6e6", lw=0.8)
        ax.set_ylim(-0.5, len(rows) - 0.3)
        ax.margins(x=0.15)
        ax.set_title(names[area], fontsize=10.5, loc="left")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.grid(axis="x", color="#e6e6e6", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
        ax.set_xlabel("toplam gecikmedeki değişim (%); solda olan daha iyi", color="#666666")
    axes[0][0].set_yticks(
        range(len(rows)), [f"{HOURS[h]} · {LABELS[s]}" for h, s in reversed(rows)]
    )
    seeds = data["areas"][areas[0]]["scenarios"]["am_peak_100"]["seeds"]
    caption = (
        f"Kaynak: SUMO simülasyonu, varsayılan talep, tohum {seeds[0]}–{seeds[-1]}. "
        "Çizgiler: %95 güven aralığı; içi boş: aralık sıfırı içeriyor."
    )
    _save(fig, out, "areas_vs_b0", caption, {})


def main(argv: list[str] | None = None) -> None:
    reg = yaml.safe_load((CONTRACTS_DIR / "intersections.yaml").read_text("utf-8"))
    twins = {a["id"]: a["twin"] for a in reg["areas"]}
    data = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"areas": {}}
    data["_note"] = "GENERATED by python -m corridor_ai.reporting.areas; simulation results."
    for arg in sys.argv[1:] if argv is None else argv:
        area, folder = arg.split("=", 1)
        lines = (Path(folder) / "runs.jsonl").read_text("utf-8").splitlines()
        data["areas"][area] = {
            "source": f"SUMO network {twins[area]} (simulation)",
            "scenarios": summarise([json.loads(x) for x in lines]),
        }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False, allow_nan=False) + "\n", "utf-8")
    names = {a["id"]: a["name"].split(" (")[0] for a in reg["areas"]}
    figure(data, names, REPO_ROOT / "presentation" / "figures")
    print("written", OUT)


if __name__ == "__main__":
    main()
