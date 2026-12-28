"""Simulated emergency vehicles for the PLACEHOLDER fixtures.

``ev_count`` emergency vehicles are inserted on the fixture's KPI corridor route.
Their times lie between warm-up + ``ev_first_after_warmup_s`` and
end - ``ev_last_before_end_s``, evenly spaced with seeded jitter. The same seed
gives the same insertion times, so preemption and no-preemption runs are
paired. EVs have a higher desired speed (speedFactor 1.3).

* ``emergency.yielding: false`` (default, approved ASSUMPTION): EVs obey
  traffic signals and other drivers do not yield.
* ``emergency.yielding: true`` (issue #5): EVs carry SUMO's ``bluelight``
  device, so vehicles within ``bluelight_reaction_dist_m`` give way (see
  ai/docs/emergency_corridor.md for SUMO's exact semantics).
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from corridor_ai.common.config import ExperimentConfig
from corridor_ai.common.paths import CACHE_DIR
from corridor_ai.common.registry import Fixture


def ev_departures(cfg: ExperimentConfig, seed: int, end_s: int) -> list[tuple[float, str]]:
    em = cfg.emergency
    start = cfg.sim.warmup_s + em.ev_first_after_warmup_s
    stop = end_s - em.ev_last_before_end_s
    if em.ev_count <= 0 or stop <= start:
        return []
    rng = np.random.default_rng(seed + 7_000_000)
    slot = (stop - start) / em.ev_count
    out = []
    for i in range(em.ev_count):
        t = start + (i + 0.5) * slot + rng.uniform(-0.25, 0.25) * slot
        vtype = "firebrigade" if rng.random() < em.ev_firebrigade_share else "emergency"
        out.append((round(float(t), 1), vtype))
    return out


def write_ev_routes(fixture: Fixture, cfg: ExperimentConfig, seed: int, end_s: int) -> Path:
    if not fixture.corridor_edges:
        raise ValueError(f"fixture {fixture.name} has no corridor kpi_route")
    em = cfg.emergency
    sf = em.ev_speed_factor
    route = "" if fixture.kpi_route != "ev_fastest" else "_fastest"
    tag = route + (f"_bl{em.bluelight_reaction_dist_m:g}" if em.yielding else "")
    path = (
        CACHE_DIR
        / "ev_routes"
        / fixture.name
        / f"seed{seed}_end{end_s}_n{em.ev_count}_sf{sf:g}{tag}.rou.xml"
    )
    if path.exists():
        return path
    edges = " ".join(fixture.corridor_edges)
    params = ""
    if em.yielding:
        params = (
            '<param key="has.bluelight.device" value="true"/>'
            f'<param key="device.bluelight.reactiondist" value="{em.bluelight_reaction_dist_m:g}"/>'
        )
    lines = ["<routes>"]
    for vid, shape, color in (("emergency", "emergency", "1,1,1"),
                              ("firebrigade", "firebrigade", "1,0,0")):  # fmt: skip
        lines.append(
            f'    <vType id="{vid}" vClass="emergency" guiShape="{shape}" speedFactor="{sf}" '
            f'speedDev="0" color="{color}">{params}</vType>'
        )
    lines.append(f'    <route id="ev_corridor" edges="{edges}"/>')
    for i, (t, vtype) in enumerate(ev_departures(cfg, seed, end_s)):
        lines.append(
            f'    <vehicle id="ev{i}" type="{vtype}" route="ev_corridor" depart="{t:.1f}" '
            'departLane="best" departSpeed="max"/>'
        )
    lines.append("</routes>")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")  # unique per process (shards)
    tmp.write_text("\n".join(lines) + "\n", "utf-8")
    tmp.replace(path)
    return path
