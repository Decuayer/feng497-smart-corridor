"""CLI: python -m corridor_twin {build,scan,validate,camera} (run in simulation/).

The contract registry (lane_map.json, phase_plans.json) is exported from the twin by
`python ai/scripts/export_contract_registry.py [--check]` (repo root)."""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m corridor_twin", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="rebuild network, plans, demand and scenarios")
    b.add_argument("--check", action="store_true", help="rebuild in a temp dir and compare")
    b.add_argument("--config", default=None)
    s = sub.add_parser("scan", help="entry-load factor per hour (capacity scan)")
    s.add_argument("--hours", nargs="*", default=["am", "pm", "off_peak"])
    s.add_argument("--factors", nargs="*", type=float, default=[1.0, 0.75, 0.5, 0.35, 0.25, 0.15])
    s.add_argument("--knob", choices=["entry", "observed"], default="entry")
    v = sub.add_parser("validate", help="GEH, travel times, network state; writes the report")
    v.add_argument("--seeds", nargs="*", type=int, default=[1000, 1001, 1002])
    v.add_argument("--tag", default="", help="output suffix, e.g. _full_observed_demand")
    c = sub.add_parser("camera", help="camera-calibrated scenario from a recorded Tekel session")
    c.add_argument("session", help="session folder with flows_5min.jsonl (corridor_edge flows)")
    c.add_argument("--seeds", nargs="*", type=int, default=[1000, 1001, 1002])
    c.add_argument("--scale", type=float, default=1.0, help="factor on the measured flows")
    args = ap.parse_args(argv)

    from corridor_twin.config import load_config

    cfg = load_config(getattr(args, "config", None))
    if args.cmd == "camera":
        from pathlib import Path

        from corridor_twin.camera import build_camera

        res = build_camera(cfg, Path(args.session), args.seeds, scale=args.scale)
        return 0 if res["geh_bins"] else 1
    if args.cmd == "build" and not args.check:
        from corridor_twin.build import build

        print(build(cfg))
        return 0
    if args.cmd == "build":
        from corridor_twin.build import check

        diff = check(cfg, cfg.path.parent.parent.parent / ".cache" / "check")
        if diff:
            print("out of date (rebuild with `python -m corridor_twin build`):", *diff, sep="\n  ")
            return 1
        print("build is reproducible: committed outputs match a fresh rebuild")
        return 0
    if args.cmd == "scan":
        from corridor_twin.calibrate import scan

        scan(cfg, args.hours, args.factors, knob=args.knob)
        return 0
    if args.cmd == "validate":
        from corridor_twin.calibrate import validate

        validate(cfg, args.seeds, args.tag)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
