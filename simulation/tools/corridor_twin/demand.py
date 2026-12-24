"""Demand of the twin: IZUM-calibrated O/D as Poisson route flows, plus ESHOT buses.

Method (documented in simulation/README.md, decisions marked ASSUMPTION):

1. **Targets.** IZUM Cumhuriyet Blv. medians (recent weekdays) for the AM peak hour at the
   mapped count points; other hours via the profile of Anadolu Cd. (`hour_profile`).
2. **Entries.** Every arterial boundary entry gets `lanes x rate(road class) x rho x
   profile(hour)`; `rho` is the load (flow / lanes x class rate) of the observed count
   points (`fit_rho`), so unobserved entries are scaled to the observed ones. Local
   streets cut by the bounding box get small fixed rates.
3. **Routes.** randomTrips gives candidate routes (fastest paths, fringe-weighted);
   routeSampler picks routes so the entry counts and the observed points match, and
   writes Poisson flows (`-f poisson`), so SUMO's `--seed` varies arrivals and `--scale`
   scales demand. Tool choice: routeSampler, because the observations are edge counts
   (no O/D survey or TAZ exists for od2trips; flowrouter needs counts on all entries
   *and* exits).
4. **Buses.** ESHOT lines grouped by the corridor they use to reach Konak; departures in the
   hour from the weekday timetable become fixed-route bus flows.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from corridor_twin.config import TwinConfig

HOURS = ("am", "pm", "off_peak")
# hour label -> (start, end) clock time of the modelled hour
CLOCK = {"am": ("07:30", "08:30"), "pm": ("17:00", "18:00"), "off_peak": ("19:00", "20:00")}

# ASSUMPTION: vehicle mix of urban traffic (no classified counts in the area). The camera
# flows (Phase 4) report classes; until then: 88 % cars (incl. taxis), 8 % light
# commercial, 4 % motorcycles. Buses come from the ESHOT timetable.
VTYPES = "\n".join(
    [
        '    <vType id="car" vClass="passenger" guiShape="passenger" color="0.8,0.8,0.8"/>',
        '    <vType id="light_commercial" vClass="delivery" guiShape="delivery" length="6.5" maxSpeed="27.8" accel="2.0" color="0.6,0.6,0.9"/>',  # noqa: E501
        '    <vType id="motorcycle" vClass="motorcycle" guiShape="motorcycle" length="2.2" color="0.9,0.7,0.2"/>',  # noqa: E501
        '    <vType id="bus" vClass="bus" guiShape="bus" length="12" accel="1.2" decel="4.0" maxSpeed="20" color="0.1,0.6,0.2"/>',  # noqa: E501
        '    <vTypeDistribution id="mix" vTypes="car light_commercial motorcycle" probabilities="0.88 0.08 0.04"/>',  # noqa: E501
    ]
)


# ------------------------------------------------------------------ targets
def _clock_h(t: Any) -> float:
    h, m = str(t)[:5].split(":")
    return int(h) + int(m) / 60


def load_izum(cfg: TwinConfig):
    import pandas as pd

    spec = cfg.raw["demand"]["izum"]
    path = os.environ.get(spec["file_env"]) or str(cfg.data_file(spec["default_file"]))
    df = pd.read_excel(path)
    df["TARIH"] = pd.to_datetime(df["TARIH"])
    df = df[df["TARIH"] >= spec["since"]]
    if spec.get("weekdays_only", True):
        df = df[df["TARIH"].dt.day_of_week < 5]
    df["b"] = df["BASLAMA"].map(_clock_h)
    df["e"] = df["BITIS"].map(_clock_h)
    df = df[df["e"] > df["b"]]
    df["vph"] = df["ARAC_SAYISI"] / (df["e"] - df["b"])
    return df


def hour_profile(df, artery: str, am_window: tuple[str, str]) -> dict[str, Any]:
    """Ratios of the profile artery's hourly medians to its AM-peak level.

    The profile artery is counted inbound in the morning and outbound in the evening (one
    direction per window, several rows per date), so the ratios compare the peak
    direction of each window: ASSUMPTION, the tidal flows are symmetric, so the evening
    outbound peak stands for the evening level of the whole corridor."""
    a = df[df["ANA_ARTER_ADI"] == artery]

    def med(b: str, e: str) -> tuple[float, int]:
        s = a[(a["b"] == _clock_h(b)) & (a["e"] == _clock_h(e))]
        return float(s["vph"].median()), int(len(s))

    b0, b1 = _clock_h(am_window[0]), _clock_h(am_window[1])
    am_parts = [med(f"{h:02d}:00", f"{h + 1:02d}:00") for h in range(int(b0), int(b1))]
    am = sum(v for v, _ in am_parts) / len(am_parts)
    pm, n_pm = med("17:00", "18:00")
    off, n_off = med("19:00", "20:00")
    return {
        "artery": artery,
        "am_vph": round(am, 1),
        "pm_vph": round(pm, 1),
        "off_peak_vph": round(off, 1),
        "n_rows": {"am": [n for _, n in am_parts], "pm": n_pm, "off_peak": n_off},
        "ratio": {"am": 1.0, "pm": round(pm / am, 3), "off_peak": round(off / am, 3)},
    }


def hour_profile_daily(df, artery: str, am_window: tuple[str, str]) -> dict[str, Any]:
    """As `hour_profile`, but on the day's total of the direction: normal lanes + reversible lane.

    The artery has two rows per date and window, `EK_SERIT` 0 (normal lanes) and 1 (the reversible
    extra lane, a quarter of their flow). `hour_profile` takes one median over both kinds of rows,
    which is neither; its evening ratio (1.14) is wrong and v1 and v2 are built on it.
    19:00-20:00: only days whose extra lane was counted until 20:00. On those days the normal
    lanes are listed until 19:30 with a full hour's traffic: ASSUMPTION, a slip in the end time."""
    a = df[df["ANA_ARTER_ADI"] == artery]

    def totals(b: str, e: str, main_end: str | None = None):
        m = a[(a["b"] == _clock_h(b)) & (a["EK_SERIT"] == 0) & (a["e"] == _clock_h(main_end or e))]
        x = a[(a["b"] == _clock_h(b)) & (a["EK_SERIT"] == 1) & (a["e"] == _clock_h(e))]
        by = [r.groupby(["TARIH", "ISTIKAMET"])["ARAC_SAYISI"].sum() for r in (m, x)]
        hours = _clock_h(e) - _clock_h(b)
        return ((by[0] + by[1]).dropna()) / hours

    b0, b1 = _clock_h(am_window[0]), _clock_h(am_window[1])
    parts = [totals(f"{h:02d}:00", f"{h + 1:02d}:00") for h in range(int(b0), int(b1))]
    am = sum(float(s.median()) for s in parts) / len(parts)
    pm, off = totals("17:00", "18:00"), totals("19:00", "20:00", main_end="19:30")
    return {
        "artery": artery,
        "method": "daily totals of normal and reversible lanes",
        "am_vph": round(am, 1),
        "pm_vph": round(float(pm.median()), 1),
        "off_peak_vph": round(float(off.median()), 1),
        "n_days": {"am": [len(s) for s in parts], "pm": len(pm), "off_peak": len(off)},
        "ratio": {"am": 1.0, "pm": round(float(pm.median()) / am, 3),
                  "off_peak": round(float(off.median()) / am, 3)},
    }  # fmt: skip


def izum_targets(cfg: TwinConfig) -> dict[str, Any]:
    """Observed targets (veh/h) per count point and hour; aggregates only."""
    spec = cfg.raw["demand"]["izum"]
    df = load_izum(cfg)
    profile = hour_profile_daily if spec.get("profile_method") == "daily_totals" else hour_profile
    prof = profile(df, spec["profile_artery"], tuple(spec["am_window"]))
    b, e = (_clock_h(x) for x in CLOCK["am"])
    points = {}
    for pid, p in spec["points"].items():
        s = df[
            (df["ANA_ARTER_ADI"] == p["artery"])
            & (df["ISTIKAMET"] == p["direction"])
            & (df["b"] == b)
            & (df["e"] == e)
        ]
        am = float(s["vph"].median())
        points[pid] = {
            "edge": p["edge"],
            "artery": p["artery"],
            "direction": p["direction"],
            "n_days": int(len(s)),
            "am_iqr": [round(float(s["vph"].quantile(q)), 1) for q in (0.25, 0.75)],
            "vph": {h: round(am * prof["ratio"][h], 1) for h in HOURS},
            # only the AM value is observed; the others are profile-scaled (ASSUMPTION)
            "observed": {"am": True, "pm": False, "off_peak": False},
        }
    return {"since": spec["since"], "profile": prof, "points": points}


# ------------------------------------------------------------------ entries
def _class(edge_type: str) -> str:
    t = edge_type.removeprefix("highway.")
    return t.removesuffix("_link")


def _boundary(node) -> bool:
    """A node where the network was cut: it connects to a single neighbour node."""
    nb = {e.getFromNode().getID() for e in node.getIncoming()}
    nb |= {e.getToNode().getID() for e in node.getOutgoing()}
    return len(nb - {node.getID()}) == 1


def cordon(node) -> bool:
    """A boundary node where the road really ends. `_boundary` also accepts a one-way street that
    was cut in two inside a joined junction: both halves touch the same junction. Such a street
    is recognised by its OSM way, which arrives and leaves with the same direction."""
    way = lambda e: e.getID().split("#")[0]  # noqa: E731
    through = {way(e) for e in node.getIncoming()} & {way(e) for e in node.getOutgoing()}
    return _boundary(node) and not through


def boundary_entries(net) -> list:
    return sorted(
        (e for e in net.getEdges() if e.allows("passenger") and _boundary(e.getFromNode())),
        key=lambda e: e.getID(),
    )


def entry_rates(entries, rates: dict[str, float]) -> dict[str, float]:
    """veh/h per entry at rho = 1: lanes x rate of the road class."""
    out = {}
    for e in entries:
        r = rates.get(_class(e.getType()), rates["default"])
        lanes = sum(1 for ln in e.getLanes() if ln.allows("passenger"))
        out[e.getID()] = lanes * r
    return out


def read_routes(path: Path) -> list[list[str]]:
    out = []
    for _, el in ET.iterparse(path):
        if el.tag == "route" and el.get("edges"):
            out.append(el.get("edges").split())
        el.clear()
    return out


def fit_rho(net, targets: dict[str, float], rates: dict[str, float], cap: float) -> float:
    """Load factor of the arterial entries: the mean ratio of the observed points' flow to
    their own lanes x class rate (volume/capacity at g/C 0.5), capped at `cap`.

    ASSUMPTION: the unobserved arterial entries run at the same load as the observed
    points. (Fitting it through the candidate routes was tried first and rejected: few
    random routes pass the two points, so it inflated every entry to ~61,000 veh/h.)"""
    ratios = []
    for edge, vph in targets.items():
        e = net.getEdge(edge)
        lanes = sum(1 for ln in e.getLanes() if ln.allows("passenger"))
        ratios.append(vph / (lanes * rates.get(_class(e.getType()), rates["default"])))
    return min(sum(ratios) / len(ratios), cap)


def write_counts(
    path: Path,
    counts: dict[str, float],
    end_s: int,
    interval_s: int,
    label: str,
    series: dict[str, list[float]] | None = None,
) -> None:
    """edgeData file for routeSampler: veh/h -> vehicles per interval. `counts` are flat in
    the hour; `series` (edge -> veh/h per interval, e.g. camera bins) overrides them."""
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', f"<!-- {label} -->", "<data>"]
    for k, b in enumerate(range(0, end_s, interval_s)):
        e = min(b + interval_s, end_s)
        lines.append(f'  <interval id="i{b}" begin="{b}" end="{e}">')
        now = dict(counts)
        for edge, vals in (series or {}).items():
            now[edge] = vals[min(k, len(vals) - 1)]
        for edge, vph in sorted(now.items()):
            n = vph * (e - b) / 3600
            lines.append(f'    <edge id="{edge}" entered="{n:.2f}"/>')
        lines.append("  </interval>")
    path.write_text("\n".join(lines + ["</data>"]) + "\n", "utf-8")


# ------------------------------------------------------------------ SUMO tools
def _tools() -> Path:
    from corridor_ai.netbuild.osm_v1 import sumo_home

    return sumo_home() / "tools"


def _run(cmd: list[str], log: Path) -> None:
    with open(log, "w", encoding="utf-8") as fh:
        r = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"command failed ({r.returncode}), see {log}")


def candidate_routes(cfg: TwinConfig, net_file: Path, out: Path) -> Path:
    c = cfg.raw["demand"]["candidates"]
    n = int(c["trips"])
    _run(
        [
            sys.executable,
            str(_tools() / "randomTrips.py"),
            "-n", str(net_file),
            "-o", str(out.with_suffix(".trips.xml")),
            "-r", str(out),
            "--seed", str(c["seed"]),
            "-b", "0", "-e", "3600", "-p", f"{3600 / n:.6f}",
            "--fringe-factor", str(c["fringe-factor"]),
            "--min-distance", str(c["min-distance"]),
            "--vehicle-class", "passenger", "--vclass", "passenger",
            "--remove-loops", "--validate",
        ],
        out.with_suffix(".log"),
    )  # fmt: skip
    return out


def no_rat_runs(routes: list[list[str]], net, local: set[str]) -> list[list[str]]:
    """Cordon model: keep routes that start and end at the network boundary and use local
    streets only for access and egress there.

    ASSUMPTION: all modelled traffic crosses the cordon of the pilot area; trips that start
    or end inside it (parking, deliveries, the Kemeraltı street grid) are not modelled.
    Without this filter the random candidates (a) cut through the street grid, where they
    deadlock at priority junctions, and (b) start on inner arterial edges (even on a count
    edge), where SUMO cannot insert them into the queues (backlog)."""
    out = []
    for r in routes:
        if not (_boundary(net.getEdge(r[0]).getFromNode())
                and _boundary(net.getEdge(r[-1]).getToNode())):  # fmt: skip
            continue
        cls = [_class(net.getEdge(e).getType()) in local for e in r]
        i, j = 0, len(r)
        while i < j and cls[i]:
            i += 1
        while j > i and cls[j - 1]:
            j -= 1
        if i < j and not any(cls[i:j]):
            out.append(r)
    return out


def write_routes(path: Path, routes: list[list[str]]) -> Path:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<routes>"]
    lines += [f'    <route id="c{k}" edges="{" ".join(r)}"/>' for k, r in enumerate(routes)]
    path.write_text("\n".join(lines + ["</routes>"]) + "\n", "utf-8")
    return path


def route_sampler(cand: Path, counts: Path, out: Path, end_s: int, seed: int, prefix: str) -> Path:
    _run(
        [
            sys.executable,
            str(_tools() / "routeSampler.py"),
            "-r", str(cand),
            "-d", str(counts),
            "-o", str(out),
            "-f", "poisson",
            "--seed", str(seed),
            "-b", "0", "-e", str(end_s),
            "--prefix", prefix,
            "-a", 'type="mix" departLane="best" departSpeed="max"',
            "--mismatch-output", str(out.with_suffix(".mismatch.xml")),
        ],
        out.with_suffix(".log"),
    )  # fmt: skip
    return out


# ------------------------------------------------------------------ buses
BUS_GROUPS = {
    # group: (keywords in line name/route, inbound entry, outbound exit). Order matters:
    # the first group whose keyword matches takes the line. ASSUMPTION: grouping by the
    # route description; terminals inside Konak are not modelled (buses end/start at
    # the Konak Pier junction).
    "konak_tunnel": (r"KONAK TÜNEL", "349275248", "402240192"),
    "north": (
        r"TALATPAŞA|ALTINYOL|ANADOLU|ALSANCAK|MANAVKUYU|HALKAPINAR",
        "496988379",
        "496988377",
    ),
    "east_gaziler": (r"GAZİLER|GÜRÇEŞME|BASMANE GAR", "1403396368#0", "-1090316117#0"),
    "east_yesildere": (
        r"YEŞİLDERE|KAPILAR|KEMER|BASMANE|YENİŞEHİR|GAZİ BULV",
        "542990800#0",
        "23615731#2",
    ),
    "south_varyant": (r"VARYANT|ÜÇYOL|KARABAĞLAR|BOZYAKA|FIRAT", "216595404#0", "-216595404#2"),
    "south_esrefpasa": (r"EŞREFPAŞA|İKİÇEŞMELİK|ŞATO", "1158210806", "1158210801"),
    "west": (r"MİTHATPAŞA|İNÖNÜ|SAHİL|KARATAŞ|ASANSÖR", "402240204#0", "193294044#0"),
}
KONAK_EXIT, KONAK_ENTRY = "23616116#3", "713181702#0"  # Mustafa Kemal Sahil Blv. W/E


def bus_frequencies(cfg: TwinConfig, hour: str) -> dict[str, dict[str, Any]]:
    """Weekday departures per group in the modelled hour (inbound = to Konak)."""
    import pandas as pd

    if not cfg.raw["demand"].get("buses"):
        return {}
    spec = cfg.raw["demand"]["buses"]
    lines = pd.read_csv(cfg.data_file(spec["lines_file"]), sep=";")
    times = pd.read_csv(cfg.data_file(spec["times_file"]), sep=";")
    times = times[times["TARIFE_ID"] == 1]  # ASSUMPTION: tariff 1 = weekday timetable
    b, e = (_clock_h(x) for x in CLOCK[hour])
    out: dict[str, dict[str, Any]] = {g: {"lines": [], "in": 0, "out": 0} for g in BUS_GROUPS}
    for _, ln in lines.iterrows():
        name = str(ln["HAT_ADI"]).upper()
        if "KONAK" not in name and "LOZAN" not in name and "GÜMRÜK" not in name:
            continue  # ASSUMPTION: only lines ending in the centre cross the pilot area
        text = f"{name} {str(ln['GUZERGAH_ACIKLAMA']).upper()}"
        group = next((g for g, (kw, _, _) in BUS_GROUPS.items() if re.search(kw, text)), None)
        if group is None:
            continue
        t = times[times["HAT_NO"] == ln["HAT_NO"]]
        # the file repeats a line's timetable several times (same SIRA/times): unique times
        n_in = sum(1 for x in set(t["GIDIS_SAATI"].dropna()) if b <= _clock_h(x) < e)
        n_out = sum(1 for x in set(t["DONUS_SAATI"].dropna()) if b <= _clock_h(x) < e)
        if n_in + n_out:
            out[group]["lines"].append(str(ln["HAT_NO"]))
            out[group]["in"] += n_in
            out[group]["out"] += n_out
    return out


def _cut(path: list[str], net, light: str, keep: str) -> list[str]:
    """Cut a path at the pilot light: keep the part before ('before') or after it."""
    for i, (a, b) in enumerate(zip(path, path[1:], strict=False)):
        conns = net.getEdge(a).getOutgoing().get(net.getEdge(b), [])
        if any(c.getTLSID() == light for c in conns):
            return path[: i + 2] if keep == "before" else path[i:]
    return path


def bus_ends(cfg: TwinConfig) -> dict[str, list[str]]:
    """`demand.buses.ends`: group (or `konak`: exit and entry on the coast road) -> [entry, exit]
    for twins whose roads end elsewhere than those of v1."""
    return cfg.raw["demand"]["buses"].get("ends") or {}


def network_bus_routes(cfg: TwinConfig, net) -> dict[str, dict[str, list[str]]]:
    """Bus routes of this twin; none for an area without `demand.buses`."""
    return bus_routes(net, bus_ends(cfg)) if cfg.raw["demand"].get("buses") else {}


def bus_routes(net, ends: dict[str, list[str]] | None = None) -> dict[str, dict[str, list[str]]]:
    ends, out = ends or {}, {}
    konak_exit, konak_entry = ends.get("konak", (KONAK_EXIT, KONAK_ENTRY))
    for g, (_, entry, exit_) in BUS_GROUPS.items():
        entry, exit_ = ends.get(g, (entry, exit_))
        p_in, _ = net.getFastestPath(net.getEdge(entry), net.getEdge(konak_exit), vClass="bus")
        p_out, _ = net.getFastestPath(net.getEdge(konak_entry), net.getEdge(exit_), vClass="bus")
        if not p_in or not p_out:
            raise RuntimeError(f"bus group {g}: no route")
        r_in = _cut([e.getID() for e in p_in], net, "konak_pier", "before")
        r_out = _cut([e.getID() for e in p_out], net, "konak_pier", "after")
        out[g] = {"in": r_in, "out": r_out}
    return out


def bus_xml(freq: dict, routes: dict, end_s: int) -> list[str]:
    lines = []
    for g, f in freq.items():
        for d in ("in", "out"):
            n = f[d]
            if not n:
                continue
            lines.append(f'    <route id="bus_{g}_{d}" edges="{" ".join(routes[g][d])}"/>')
            lines.append(
                f'    <flow id="bus_{g}_{d}" type="bus" route="bus_{g}_{d}" begin="0" '
                f'end="{end_s}" period="exp({n / 3600:.6f})" departLane="best"/>'
            )
    return lines


# ------------------------------------------------------------------ assemble
@dataclass
class HourDemand:
    hour: str
    routes_file: Path
    rho: float
    counts: dict[str, float]  # edge -> veh/h requested from routeSampler
    targets: dict[str, float]  # observed point edge -> veh/h
    buses: dict[str, Any]


def entry_usage(sampled: Path, interval_s: int) -> dict[tuple[str, int], float]:
    """Vehicles per (first edge, interval index) in a routeSampler Poisson-flow file."""
    use: dict[tuple[str, int], float] = {}
    for fl in ET.parse(sampled).getroot().iter("flow"):
        route = fl.find("route")
        period = fl.get("period", "")
        if route is None or not period.startswith("exp("):
            continue
        rate = float(period[4:-1])
        b, e = float(fl.get("begin")), float(fl.get("end"))
        key = (route.get("edges").split()[0], int(b // interval_s))
        use[key] = use.get(key, 0.0) + rate * (e - b)
    return use


def sample_two_stage(
    cand: Path,
    work: Path,
    tag: str,
    counts: dict[str, float],
    observed: set[str],
    end_s: int,
    step: int,
    label: str,
    series: dict[str, list[float]] | None = None,
) -> list[Path]:
    """Observations first: stage A matches only the observed edges; stage B fills the
    remaining (assumed) entry demand with routes that avoid the observed edges (count 0
    there, so they are not exceeded). One routeSampler run with both kinds of counts
    treats the assumptions as limits as strict as the observations: once the entries are
    scaled for capacity, the observed flows could not be reached."""
    obs_counts = {e: v for e, v in counts.items() if e in observed}
    afile = work / f"{tag}.obs.counts.xml"
    write_counts(afile, obs_counts, end_s, step, f"{label} (observed)", series)
    a = route_sampler(cand, afile, work / f"{tag}.obs.rou.xml", end_s, 42, f"{tag}_obs")
    used = entry_usage(a, step)
    n_int = -(-end_s // step)
    fill: dict[str, list[float]] = {}
    for e, vph in counts.items():
        if e in observed:
            fill[e] = [0.0] * n_int
            continue
        vals = []
        for k in range(n_int):
            dur = min((k + 1) * step, end_s) - k * step
            left = vph * dur / 3600 - used.get((e, k), 0.0)
            vals.append(max(0.0, left) * 3600 / dur)
        fill[e] = vals
    bfile = work / f"{tag}.fill.counts.xml"
    write_counts(bfile, {}, end_s, step, f"{label} (entries)", fill)
    b = route_sampler(cand, bfile, work / f"{tag}.fill.rou.xml", end_s, 43, f"{tag}_fill")
    return [a, b]


def merge_routes(sampled: Path | list[Path], bus_lines: list[str], out: Path, header: str) -> None:
    body = []
    for f in sampled if isinstance(sampled, list) else [sampled]:
        for el in ET.parse(f).getroot():
            if el.tag in ("route", "flow", "vehicle"):
                body.append("    " + ET.tostring(el, encoding="unicode").strip())
    text = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f"<!-- {header} -->\n<routes>\n{VTYPES}\n" + "\n".join(body + bus_lines) + "\n</routes>\n"
    )
    from .scenarios import sort_by_depart  # stage A + stage B + buses: SUMO needs one order

    out.write_text(sort_by_depart(text), "utf-8")


def build_hour(
    cfg: TwinConfig,
    net,
    net_file: Path,
    cand: Path,
    targets: dict[str, Any],
    hour: str,
    out: Path,
    extra_counts: dict[str, float] | None = None,
    label: str = "",
    entry_scale: float | None = None,
    obs_scale: float = 1.0,
    series: dict[str, list[float]] | None = None,
    interval_s: int | None = None,
    end_s: int | None = None,
) -> HourDemand:
    work = cfg.work_dir
    sc = cfg.raw["scenarios"]
    end_s = end_s or int(sc["warmup_s"]) + int(sc["hour_s"])
    entries = boundary_entries(net)
    base = entry_rates(entries, cfg.raw["demand"]["entry_rate_veh_h_per_lane"])
    # obs_scale < 1: the twin cannot carry the observed peak without gridlock; the runnable
    # scenario takes this share of it (validation still compares with the full counts).
    obs = {p["edge"]: p["vph"][hour] * obs_scale for p in targets["points"].values()}
    obs.update(extra_counts or {})
    dem = cfg.raw["demand"]
    am_obs = {p["edge"]: p["vph"]["am"] for p in targets["points"].values()}
    rho_am = fit_rho(net, am_obs, dem["entry_rate_veh_h_per_lane"], float(dem["max_load"]))
    ratio = targets["profile"]["ratio"][hour]
    scale = float(dem.get("entry_scale", 1.0)) if entry_scale is None else entry_scale
    rho = rho_am * ratio * scale
    local = set(dem["local_classes"])
    counts = {
        e: v * ratio * scale * (1.0 if _class(net.getEdge(e).getType()) in local else rho_am)
        for e, v in base.items()
    }
    counts.update(obs)
    tag = out.stem.split(".")[0]
    cfile = work / f"{tag}.counts.xml"
    step = interval_s or int(cfg.raw["demand"]["interval_s"])
    for edge, vals in (series or {}).items():
        obs[edge] = sum(vals) / len(vals)  # reported target: the mean of the series
    write_counts(cfile, counts, end_s, step, label or tag, series)  # the full targets
    observed = set(obs) | set(series or {})
    sampled = sample_two_stage(cand, work, tag, counts, observed, end_s, step, label or tag, series)
    freq = bus_frequencies(cfg, hour)
    buses = bus_xml(freq, bus_routes(net), end_s)
    head = (
        f"izmir_twin_v1 demand, {label or tag}: routeSampler Poisson flows (IZUM-calibrated, "
        f"rho={rho:.3f}) + ESHOT buses. GENERATED by `python -m corridor_twin build`."
    )
    merge_routes(sampled, buses, out, head)
    return HourDemand(hour, out, rho, counts, obs, freq)


def route_lane_flows(routes_file: Path, net, measure_s: float) -> dict[str, float]:
    """Edge flows (veh/h) implied by the flows of a routes file (Poisson rates)."""
    rates: dict[str, float] = Counter()
    root = ET.parse(routes_file).getroot()
    route_edges = {r.get("id"): r.get("edges").split() for r in root.iter("route") if r.get("id")}
    for f in root.iter("flow"):
        m = re.match(r"exp\(([0-9.eE+-]+)\)", f.get("period", ""))
        if not m:
            continue
        rate = float(m.group(1)) * 3600 * (float(f.get("end")) - float(f.get("begin"))) / measure_s
        r = f.find("route")
        edges = r.get("edges").split() if r is not None else route_edges[f.get("route")]
        for e in edges:
            rates[e] += rate
    return dict(rates)


def summary(h: HourDemand) -> dict[str, Any]:
    return {
        "hour": h.hour,
        "clock": CLOCK[h.hour],
        "rho": round(h.rho, 4),
        "entry_total_vph": round(sum(v for k, v in h.counts.items() if k not in h.targets)),
        "targets_vph": {k: round(v, 1) for k, v in h.targets.items()},
        "bus_departures": {g: {"in": f["in"], "out": f["out"], "lines": f["lines"]}
                           for g, f in h.buses.items()},
    }  # fmt: skip


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")
