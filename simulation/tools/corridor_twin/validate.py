"""Calibration and validation of the twin.

* **Flows:** GEH = sqrt(2 (m - c)^2 / (m + c)) on hourly-equivalent flows per count point and
  15-min interval of the measured hour; target GEH < 5 for >= 85 % of them.
* **Travel times:** IZBB segment speeds (`izbb-hiz-sure-verileri.xlsx`, snapshots at 08:15,
  09:15 and 19:05). Only Marina Kavşağı <-> Konak Pier touches the network, and only its
  last part (Mustafa Kemal Sahil Blv. into Konak); the simulated speed on that part is
  compared with the observed segment speed (ASSUMPTION: the segment's mean speed holds on
  the part inside the network); MAPE per segment and snapshot.
* **Network state:** teleports, vehicles that could not enter (backlog), mean speed.
"""

from __future__ import annotations

import math
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

# segment -> (direction in the network, snapshot hours, scenario hour)
SPEED_SEGMENTS = {
    ("Marina Kavşağı", "Konak Pier"): {"from": "713181702#0", "to_light": "konak_pier"},
    ("Konak Pier", "Marina Kavşağı"): {"from_light": "konak_pier", "to": "23616116#3"},
}


def speed_segments(raw: dict[str, Any]) -> dict[tuple[str, str], dict[str, str]]:
    """The segments of a twin: `validation.speed_segments` of its config, else those of v1."""
    own = raw.get("validation", {}).get("speed_segments")
    return {tuple(s["between"]): s for s in own} if own else SPEED_SEGMENTS


SNAPSHOT_SCENARIO = {"08:15": "am_peak", "09:15": "am_peak", "19:05": "base"}


def geh(model_vph: float, count_vph: float) -> float:
    s = model_vph + count_vph
    return 0.0 if s <= 0 else math.sqrt(2 * (model_vph - count_vph) ** 2 / s)


def geh_share(values: list[float], limit: float = 5.0) -> float:
    return sum(1 for g in values if g < limit) / len(values) if values else 0.0


def mape(pairs: list[tuple[float, float]]) -> float:
    """Mean absolute percentage error of (model, observed) pairs, in %."""
    return 100 * sum(abs(m - o) / o for m, o in pairs) / len(pairs) if pairs else float("nan")


def run(sumocfg: Path, seed: int, out_dir: Path, period_s: int = 900) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    add = out_dir / "edgedata.add.xml"
    data = out_dir / f"edgedata_s{seed}.xml"
    add.write_text(
        f'<additional><edgeData id="d" file="{data.name}" period="{period_s}"/></additional>\n',
        "utf-8",
    )
    stats = out_dir / f"stats_s{seed}.xml"
    r = subprocess.run(
        [
            "sumo", "-c", str(sumocfg), "--seed", str(seed),
            "--additional-files", str(add),
            "--statistic-output", str(stats),
            "--output-prefix", "",
        ],
        capture_output=True, text=True, cwd=out_dir,
    )  # fmt: skip
    if r.returncode != 0:
        raise RuntimeError(f"sumo failed: {r.stderr[-500:]}")
    if not data.exists():  # edgeData file is written relative to the additional file
        data = add.parent / data.name
    return {"edgedata": data, "stats": read_stats(stats)}


def read_stats(path: Path) -> dict[str, float]:
    root = ET.parse(path).getroot()
    v = root.find("vehicles")
    t = root.find("teleports")
    trip = root.find("vehicleTripStatistics")
    return {
        "loaded": float(v.get("loaded")),
        "inserted": float(v.get("inserted")),
        "backlog": float(v.get("waiting")),
        "teleports": float(t.get("total")),
        "teleports_jam": float(t.get("jam")),
        "teleports_yield": float(t.get("yield")),
        "mean_speed_ms": float(trip.get("speed")),
        "mean_timeloss_s": float(trip.get("timeLoss")),
    }


def edge_intervals(edgedata: Path, edges: set[str]) -> dict[str, list[dict[str, float]]]:
    out: dict[str, list[dict[str, float]]] = {e: [] for e in edges}
    for iv in ET.parse(edgedata).getroot().iter("interval"):
        b, e = float(iv.get("begin")), float(iv.get("end"))
        seen = set()
        for ed in iv.iter("edge"):
            if ed.get("id") in edges:
                seen.add(ed.get("id"))
                out[ed.get("id")].append({
                    "begin": b, "end": e,
                    "entered_vph": float(ed.get("entered", 0)) * 3600 / (e - b),
                    "speed_ms": float(ed.get("speed", "nan")),
                    "traveltime_s": float(ed.get("traveltime", "nan")),
                })  # fmt: skip
        for ed_id in edges - seen:
            out[ed_id].append({"begin": b, "end": e, "entered_vph": 0.0,
                               "speed_ms": float("nan"), "traveltime_s": float("nan")})  # fmt: skip
    return out


def geh_table(edgedata: Path, targets: dict[str, float], warmup_s: float) -> list[dict[str, Any]]:
    """GEH per count point and measured interval (after warm-up)."""
    rows = []
    for edge, ivs in edge_intervals(edgedata, set(targets)).items():
        for iv in ivs:
            if iv["begin"] < warmup_s:
                continue
            rows.append({
                "edge": edge, "begin": iv["begin"], "model_vph": round(iv["entered_vph"], 1),
                "count_vph": round(targets[edge], 1),
                "geh": round(geh(iv["entered_vph"], targets[edge]), 2),
            })  # fmt: skip
    return rows


def segment_edges(net, spec: dict[str, str]) -> list[str]:
    """Edges of the in-network part of a speed segment (fastest path)."""
    if "from" in spec:
        light = net.getTLS(spec["to_light"])
        targets = {c[0].getEdge() for c in light.getConnections()}
        best = None
        for t in targets:
            p, cost = net.getFastestPath(net.getEdge(spec["from"]), t)
            if p and (best is None or cost < best[1]):
                best = (p, cost)
        return [e.getID() for e in best[0]] if best else []
    light = net.getTLS(spec["from_light"])
    starts = {c[1].getEdge() for c in light.getConnections()}
    best = None
    for s in starts:
        p, cost = net.getFastestPath(s, net.getEdge(spec["to"]))
        if p and (best is None or cost < best[1]):
            best = (p, cost)
    return [e.getID() for e in best[0]] if best else []


def segment_speed_kmh(edgedata: Path, net, edges: list[str], warmup_s: float) -> float:
    """Length / summed mean travel time over the measured intervals (km/h)."""
    ivs = edge_intervals(edgedata, set(edges))
    length = sum(net.getEdge(e).getLength() for e in edges)
    tts = []
    for k in range(len(next(iter(ivs.values())))):
        if next(iter(ivs.values()))[k]["begin"] < warmup_s:
            continue
        tt = 0.0
        for e in edges:
            v = ivs[e][k]["traveltime_s"]
            tt += v if not math.isnan(v) else net.getEdge(e).getLength() / net.getEdge(e).getSpeed()
        tts.append(tt)
    return 3.6 * length / (sum(tts) / len(tts)) if tts else float("nan")


def observed_speeds(path: Path, since: str = "2024-01-01") -> dict[tuple[str, str, str], dict]:
    import pandas as pd

    h = pd.read_excel(path)
    h["TARIH"] = pd.to_datetime(h["TARIH"])
    h = h[(h["TARIH"] >= since) & (h["TARIH"].dt.day_of_week < 5)]
    out = {}
    for (a, b, t), g in h.groupby(["BASLAMA", "BITIS", "SAAT"]):
        out[(a, b, str(t)[:5])] = {
            "speed_kmh": float(g["HIZ"].median()),
            "time_min": float(g["SURE"].median()),
            "n": int(len(g)),
        }
    return out


def parse_rate(period: str) -> float | None:
    m = re.match(r"exp\(([0-9.eE+-]+)\)", period or "")
    return float(m.group(1)) if m else None
