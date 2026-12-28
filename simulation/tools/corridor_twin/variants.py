"""Extra demand scenarios on a finished twin; its network, plans and scenarios stay as they are.

    python -m corridor_twin.variants network/izmir_twin_v2/build_config.yaml

`<peak>_planfree`: the same counts and entry loads, solved with free green shares (`od.solve`), so
the traffic does not follow today's plans. `pm_normal`: the evening with the factor of the daily
totals (0.851 of the morning) instead of 1.14, for twins built with the wrong one."""

from __future__ import annotations

import copy
import sys
from typing import Any

import yaml

from corridor_twin import build_lp as B
from corridor_twin import scenarios as S
from corridor_twin.config import load_config

PM_FACTOR = 0.851  # izmir_twin_v3/generated/izum_targets.json: profile.ratio.pm
PEAKS = ("am_peak_100", "pm_peak_100")


def normal_evening(targets: dict[str, Any], factor: float = PM_FACTOR) -> dict[str, Any]:
    """Targets whose evening is `factor` x the counted morning."""
    out = copy.deepcopy(targets)
    for p in out["points"].values():
        p["vph"]["pm"] = p["vph"]["am"] * factor
    return out


def write(tw: B.Twin, base: str, name: str, label: str, text: str, od) -> None:
    cfg = tw.cfg
    meta = yaml.safe_load((cfg.scen_dir / base / "scenario.yaml").read_text("utf-8"))
    for k in ("name", "label", "route_files", "end_s"):
        meta.pop(k)
    meta["description"] = text
    spec = {**cfg.scenarios[base], "label": label}
    xml = B.scenario_xml(tw, name, spec, od, cfg.raw["behaviour"])
    S.write_scenario(cfg.scen_dir / name, name, label, xml, None, B.horizon_s(cfg), meta,
                     twin=cfg.name, teleport_s=meta["time_to_teleport_s"])  # fmt: skip


def main(argv: list[str]) -> int:
    cfg = load_config(argv[0])
    tw = B.load_twin(cfg)
    for base in PEAKS:
        hour = cfg.scenarios[base]["hour"]
        od = B.solve_hour(cfg, tw.net, tw.routes, tw.entries, tw.targets, hour, free_green=True)
        write(tw, base, f"{base}_planfree", f"{cfg.scenarios[base]['label']}, plan-free demand",
              "Sensitivity test: demand solved with free green shares.", od)  # fmt: skip
        print(f"{base}_planfree", round(sum(od.flows)))
    if cfg.raw["demand"]["izum"].get("profile_method") != "daily_totals":
        load = round(float(cfg.raw["demand"]["entry_load"]["am"]) * PM_FACTOR, 3)
        od = B.solve_hour(cfg, tw.net, tw.routes, tw.entries, normal_evening(tw.targets), "pm",
                          entry_load=load)  # fmt: skip
        write(tw, "pm_peak_100", "pm_normal", "Evening peak, corrected factor 0.851",
              f"Evening = {PM_FACTOR} x the counted morning; entry load {load}.", od)  # fmt: skip
        got = {e: (round(v), round(od.wanted_counts[e])) for e, v in od.counts.items()}
        print("pm_normal", round(sum(od.flows)), got)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
