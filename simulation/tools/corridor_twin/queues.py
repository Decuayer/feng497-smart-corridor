"""Queue length per approach road, in metres of street, and its speed map (time against distance).

An approach is a road from the edge of the map to a junction (`validation.approaches`). Its queue
is the length of the streets on it whose mean speed over 5 minutes is below 10 km/h: a definition
that a driver, a camera and a map service would recognise. `standing` is the unbroken part that
ends at the junction.
"""

from __future__ import annotations

import statistics
from pathlib import Path
from typing import Any

QUEUE_KMH = 10.0


def approach_paths(net, specs: list[dict[str, str]]) -> dict[str, list[str]]:
    """Name -> edges from `from` to `to` (fastest path)."""
    out = {}
    for s in specs:
        path, _ = net.getFastestPath(
            net.getEdge(s["from"]), net.getEdge(s["to"]), vClass="passenger"
        )
        if not path:
            raise ValueError(f"approach {s['name']}: no path {s['from']} -> {s['to']}")
        out[s["name"]] = [e.getID() for e in path]
    return out


def speed_map(ivs, net, path: list[str]) -> list[list[float]]:
    """km/h per 5-min interval (rows) and street (columns); an empty street counts as free."""
    rows = []
    for _, edges in ivs:
        row = []
        for e in path:
            v = edges.get(e, {})
            free = net.getEdge(e).getSpeed()
            row.append(round(3.6 * (v["speed"] if v.get("sampledSeconds", 0) > 0 else free), 1))
        rows.append(row)
    return rows


def queue_m(speeds: list[float], lengths: list[float], limit: float = QUEUE_KMH) -> dict:
    slow = [v < limit for v in speeds]
    standing = 0.0
    for s, n in zip(reversed(slow), reversed(lengths), strict=True):
        if not s:
            break
        standing += n
    total = sum(n for s, n in zip(slow, lengths, strict=True) if s)
    return {"queued_m": round(total), "standing_m": round(standing)}


def approach_queues(ivs, net, paths: dict[str, list[str]]) -> dict[str, dict[str, Any]]:
    """Per approach: mean and longest queue over the intervals of the peak hour."""
    out = {}
    for name, path in paths.items():
        lengths = [net.getEdge(e).getLength() for e in path]
        q = [queue_m(row, lengths) for row in speed_map(ivs, net, path)]
        out[name] = {
            "length_m": round(sum(lengths)),
            "mean_m": round(statistics.mean(x["queued_m"] for x in q)),
            "max_m": max(x["queued_m"] for x in q),
            "max_standing_m": max(x["standing_m"] for x in q),
        }
    return out


def table(res: dict[str, Any], scenarios: list[str]) -> str:
    """Mean over the seeds of the longest queue in the hour (km), per approach and scenario."""
    names = list(res["scenarios"][scenarios[0]]["runs"][0]["queues"])
    rows = ["| Approach | Length (km) | " + " | ".join(f"`{s}`" for s in scenarios) + " |",
            "|---|---|" + "---|" * len(scenarios)]  # fmt: skip
    for a in names:
        cells = []
        for s in scenarios:
            v = [r["queues"][a]["max_m"] / 1000 for r in res["scenarios"][s]["runs"]]
            cells.append(f"{statistics.mean(v):.2f} ({min(v):.2f}–{max(v):.2f})")
        km = res["scenarios"][scenarios[0]]["runs"][0]["queues"][a]["length_m"] / 1000
        rows.append(f"| {a} | {km:.1f} | " + " | ".join(cells) + " |")
    return "\n".join(rows) + "\n"


def figure(maps: dict[str, dict[str, Any]], out: Path, title: str, source: str) -> None:
    """Speed maps side by side; `maps`: name -> {"km": edge ends, "t": minutes, "v": rows}."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, len(maps), figsize=(4.4 * len(maps), 4.2), squeeze=False)
    mesh = None
    for ax, (name, m) in zip(axes[0], maps.items(), strict=True):
        columns = list(zip(*m["v"], strict=True))
        mesh = ax.pcolormesh(m["t"], m["km"], columns, cmap="RdYlGn", vmin=0, vmax=50)
        ax.set_title(name, fontsize=10, loc="left")
        ax.set_xlabel("minute of the run", fontsize=8)
        ax.tick_params(labelsize=8)
    axes[0][0].set_ylabel("km from the edge of the map", fontsize=8)
    fig.suptitle(title, fontsize=11, x=0.01, ha="left")
    fig.colorbar(mesh, ax=axes[0].tolist(), label="mean speed, km/h", fraction=0.03)
    fig.text(0.01, 0.005, source, fontsize=6.5, color="#555")
    fig.savefig(out, dpi=140, bbox_inches="tight")
    plt.close(fig)
