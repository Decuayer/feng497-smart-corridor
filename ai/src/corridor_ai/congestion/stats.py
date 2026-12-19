"""Paired statistics of the congestion study (docs/congestion/evaluation_plan.md).

Every strategy runs the same seeds, so differences are taken seed by seed. 95 % confidence
intervals and p-values come from the paired t-test. The exact sign-flip permutation test is reported
next to it as a check that does not assume normal differences; with 12 seeds its smallest possible
p is 0.0005, too coarse for the correction over a large family. Holm's method corrects the t-test's
p-values inside a family of comparisons.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats

ALPHA = 0.05
MIN_SEEDS = 10  # below this no significance is claimed
VEHICLE_M = 7.5  # queue length per waiting vehicle, as in the contracts
Row = dict[str, Any]


@dataclass(frozen=True)
class Metric:
    label: str
    unit: str
    better: str  # "less" | "more"
    get: Callable[[Row], float | None]
    note: str = ""


def _demand_vehicles(r: Row) -> float:
    """Vehicles that wanted to travel: finished, still inside, or never let in."""
    hours = len(r["mfd"][1:]) / 60
    return r["throughput_veh_h"] * hours + r["left_in_network"] + r["never_entered"]


def minutes_above(r: Row, critical: float) -> float:
    return float(sum(m[1] > critical for m in r["mfd"]))


def recovery_min(r: Row, critical: float, peak_end_s: float) -> float:
    """Minutes after the peak until the network stays below the critical number of vehicles. If it
    never does, the length of the cool-down (a lower bound)."""
    late = [m[0] for m in r["mfd"] if m[1] > critical and m[0] > peak_end_s]
    return (max(late) - peak_end_s) / 60 if late else 0.0


def _pilot(r: Row, key: str) -> list[float]:
    return [p[key] for p in r["pilots"].values()]


def _mean_route(r: Row, key: str) -> float | None:
    v = [x[key] / x["free_s"] for x in r["routes"].values() if x[key] is not None]
    return sum(v) / len(v) if v else None


def metrics(critical: float, peak_end_s: float = 5400.0) -> dict[str, Metric]:
    return {
        "delay": Metric("Total delay", "veh-h", "less", lambda r: r["total_delay_veh_h"],
                        "time lost against free driving plus waiting to enter; primary KPI"),
        "delay_per_vehicle": Metric(
            "Delay per vehicle", "s/veh", "less",
            lambda r: 3600 * r["total_delay_veh_h"] / _demand_vehicles(r),
            "total delay divided by all vehicles that wanted to travel"),
        "throughput": Metric("Finished trips", "veh/h", "more", lambda r: r["throughput_veh_h"]),
        "unserved": Metric("Vehicles not through at the end", "veh", "less",
                           lambda r: r["left_in_network"] + r["never_entered"],
                           "still inside plus never let in"),
        "speed": Metric("Network speed", "km/h", "more", lambda r: r["network_speed_kmh"]),
        "above_critical": Metric("Time above the critical load", "min", "less",
                                 lambda r: minutes_above(r, critical),
                                 f"more than {critical:g} vehicles in the network"),
        "recovery": Metric("Recovery after the peak", "min", "less",
                           lambda r: recovery_min(r, critical, peak_end_s),
                           "at most 30 min: then the run ends"),
        "route_ratio": Metric("Named routes: travel time / free flow", "x", "less",
                              lambda r: _mean_route(r, "mean_s")),
        "route_p90_ratio": Metric("Named routes: 90th percentile / free flow", "x", "less",
                                  lambda r: _mean_route(r, "p90_s")),
        "bus": Metric("ESHOT bus travel time", "min/km", "less", lambda r: r["bus"]["min_per_km"]),
        "pilot_delay": Metric("Control delay at the six pilots", "s/veh", "less",
                              lambda r: sum(_pilot(r, "delay_s")) / len(r["pilots"])),
        "max_queue": Metric("Longest queue at the pilots", "m", "less",
                            lambda r: VEHICLE_M * max(_pilot(r, "max_queue_veh")),
                            f"longest lane queue, {VEHICLE_M:g} m per vehicle"),
        "spillback": Metric("Green blocked by a full street", "h", "less",
                            lambda r: r["spillback_h"], "sum over all lights"),
        "side_street": Metric("Side streets: 95th percentile delay", "s/veh", "less",
                              lambda r: r["side_street_delay_p95_s"]),
        "max_red": Metric("Longest red with a waiting vehicle", "s", "less",
                          lambda r: r["max_red_s"]),
        "co2": Metric("CO₂", "g/km", "less", lambda r: r["co2_g_per_km"]),
        "fuel": Metric("Fuel", "l/100 km", "less", lambda r: r["fuel_l_per_100km"]),
        "stops": Metric("Stops", "per vehicle", "less", lambda r: r["mean_stops"]),
        "teleports": Metric("Vehicles removed from a jam by the simulator", "veh", "less",
                            lambda r: r["teleports"]),
        "deadlocks": Metric("Gridlock rings", "5-min intervals", "less",
                            lambda r: r["deadlock_intervals"]),
        "safety": Metric("Signal safety violations", "", "less",
                         lambda r: r["safety_violations"]),
    }  # fmt: skip


def mean_ci(values: Iterable[float]) -> dict[str, float | int]:
    x = np.asarray(list(values), dtype=float)
    n = len(x)
    half = float(stats.t.ppf(0.975, n - 1) * x.std(ddof=1) / math.sqrt(n)) if n > 1 else math.nan
    return {"mean": float(x.mean()), "ci95": half, "n": n}


def sign_flip_p(d: np.ndarray) -> float:
    """Exact two-sided permutation test on the mean: all 2^n ways to swap the two strategies."""
    n = len(d)
    signs = 1 - 2 * ((np.arange(2**n)[:, None] >> np.arange(n)) & 1)
    sums = np.abs(signs @ d)
    return float(np.mean(sums >= abs(d.sum()) * (1 - 1e-12)))


def paired(base: dict[int, float], new: dict[int, float]) -> dict[str, float | int | None]:
    """new - base over the common seeds. `pct` relates the mean difference to the mean of base
    (None if that is zero)."""
    seeds = sorted(base.keys() & new.keys())
    d = np.array([new[s] - base[s] for s in seeds], dtype=float)
    ref = float(np.mean([base[s] for s in seeds])) if seeds else math.nan
    out: dict[str, float | int | None] = {"n": len(seeds), **mean_ci(d)}
    out["diff"] = out.pop("mean")
    # a baseline of zero (no gridlock at all, say) has no percentage change, only `diff`
    out["pct"] = 100 * out["diff"] / ref if ref else None
    out["pct_ci95"] = abs(100 * out["ci95"] / ref) if ref else None
    sd = float(d.std(ddof=1)) if len(d) > 1 else 0.0
    out["effect_dz"] = float(d.mean() / sd) if sd else None
    if sd:
        out["p"] = float(stats.ttest_1samp(d, 0.0).pvalue)
        out["p_sign_flip"] = sign_flip_p(d)
    else:
        out["p"] = out["p_sign_flip"] = 1.0 if not d.any() else 0.0
    return out


def holm(p: dict[Any, float]) -> dict[Any, float]:
    """Holm-adjusted p-values (monotone, at most 1)."""
    out, worst = {}, 0.0
    order = sorted(p, key=lambda k: p[k])
    for i, k in enumerate(order):
        worst = max(worst, min(1.0, (len(order) - i) * p[k]))
        out[k] = worst
    return out


def verdict(c: dict[str, Any], better: str) -> str:
    """`better` | `worse` | `no clear difference` | `too few runs`."""
    if c["n"] < MIN_SEEDS:
        return "too few runs"
    if c.get("p_holm", c["p"]) >= ALPHA or not c["diff"]:
        return "no clear difference"
    return "better" if (c["diff"] < 0) == (better == "less") else "worse"


def by_seed(rows: Iterable[Row], get: Callable[[Row], float | None]) -> dict[tuple, dict]:
    """(scenario, strategy) -> seed -> value. A repeated run is an error, not an average."""
    out: dict[tuple, dict[int, float]] = defaultdict(dict)
    for r in rows:
        key = (r["scenario"], r["strategy"])
        if r["seed"] in out[key]:
            raise ValueError(f"two results for {key} seed {r['seed']}")
        if (v := get(r)) is not None and not math.isnan(v):
            out[key][r["seed"]] = float(v)
    return out


def compare(
    rows: list[Row], metric: Metric, baselines: tuple[str, ...] = ("b0", "b1")
) -> dict[str, dict[str, dict[str, Any]]]:
    """baseline -> scenario -> strategy -> paired comparison. Holm's family: every strategy x
    scenario of one metric against one baseline."""
    data = by_seed(rows, metric.get)
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for b in baselines:
        res = {k: paired(data[(k[0], b)], v) for k, v in data.items()
               if k[1] != b and (k[0], b) in data}  # fmt: skip
        adjusted = holm({k: c["p"] for k, c in res.items() if c["n"] > 1})
        table: dict[str, dict[str, Any]] = defaultdict(dict)
        for (scen, strat), c in res.items():
            c["p_holm"] = adjusted.get((scen, strat), 1.0)
            c["verdict"] = verdict(c, metric.better)
            table[scen][strat] = c
        out[b] = dict(table)
    return out
