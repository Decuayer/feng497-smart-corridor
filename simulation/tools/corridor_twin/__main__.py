"""CLI: python -m corridor_twin {build,scan,validate,camera} (run in simulation/).

The contract registry (lane_map.json, phase_plans.json) is exported from the twin by
`python ai/scripts/export_contract_registry.py [--check]` (repo root)."""

from __future__ import annotations

import argparse
import sys

from corridor_twin.paths import TWINS, twin_config


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m corridor_twin", description=__doc__)
    ap.add_argument("--twin", choices=TWINS, default="izmir_twin_v1")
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
    w = sub.add_parser("sweep", help="calibration sweep of izmir_twin_v2 (calibration seeds)")
    w.add_argument("--samples", type=int, default=40)
    w.add_argument("--seeds", nargs="*", type=int, default=[2000])
    w.add_argument("--jobs", type=int, default=12)
    w.add_argument("--points", default=None, help="JSON list of parameter sets instead of the LHS")
    w.add_argument("--tag", default="")
    w.add_argument("--stage", type=int, choices=(1, 2, 3, 4), default=1)
    c = sub.add_parser("camera", help="camera-calibrated scenario from a recorded Tekel session")
    c.add_argument("session", help="session folder with flows_5min.jsonl (corridor_edge flows)")
    c.add_argument("--seeds", nargs="*", type=int, default=[3000, 3001, 3002])
    c.add_argument("--scale", type=float, default=1.0, help="factor on the measured flows")
    c.add_argument(
        "--net-counts", action="store_true", help="inbound minus outbound (queue on the count line)"
    )
    sub.add_parser("measures", help="S6 street measures as variants of the twin")
    args = ap.parse_args(argv)

    from corridor_twin.config import load_config

    cfg = load_config(getattr(args, "config", None) or twin_config(args.twin))
    if args.cmd == "camera":
        from pathlib import Path

        if cfg.name != "izmir_twin_v1":
            from corridor_twin.camera_lp import build_camera_lp

            res = build_camera_lp(cfg, Path(args.session), args.seeds, args.net_counts)
            return 0 if res["geh_bins"] else 1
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
    if args.cmd == "measures":
        from corridor_twin.measures import build_measures

        build_measures(cfg)
        return 0
    if args.cmd == "sweep":
        import json
        from pathlib import Path

        from corridor_twin.sweep import RANGES_2, RANGES_3, RANGES_4, sweep

        pts = json.loads(Path(args.points).read_text("utf-8")) if args.points else None
        ranges = {2: RANGES_2, 3: RANGES_3, 4: RANGES_4}.get(args.stage)
        for r in sweep(cfg, args.samples, args.seeds, args.jobs, points=pts, tag=args.tag,
                       ranges=ranges)[:8]:  # fmt: skip
            print(json.dumps(r))
        return 0
    if args.cmd == "validate" and cfg.name != "izmir_twin_v1":
        from corridor_twin.validate_v2 import validate as validate_v2

        for row in validate_v2(cfg, args.seeds)["status"]:
            print("met    " if row["met"] else "NOT MET", row["target"], "|", row["measured"])
        return 0
    if args.cmd == "validate":
        from corridor_twin.calibrate import validate

        validate(cfg, args.seeds, args.tag)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
