#!/usr/bin/env python3
"""Rebuild the PLACEHOLDER fixture osm_alsancak_v1 from the raw OSM extract.

    python ai/scripts/build_osm_v1.py --config ai/sim_fixtures/osm_alsancak_v1/build_config.yaml
        [--download]   # fetch a fresh extract first (then record its sha256 in the config)

Writes osm.net.xml.gz, corridor.yaml and generated/ (tls_assign.nod.xml,
tllogic.tll.xml, build_report.md) in the fixture directory. Intermediates go to
ai/runs/_cache/build_osm_v1 (gitignored). See corridor_ai.netbuild.osm_v1.
"""

from __future__ import annotations

import argparse
import sys

from corridor_ai.netbuild.osm_v1 import BuildResult, build, load_config


def report(res: BuildResult, cfg) -> str:
    ok = [c for c in res.checks.values() if c.ok]
    lines = [
        "# osm_alsancak_v1 build report (GENERATED)",
        "",
        "> PLACEHOLDER fixture, not the real digital twin. Map data © OpenStreetMap "
        "contributors, ODbL 1.0.",
        "",
        f"- OSM extract: `{cfg.raw['osm']['file']}`, sha256 `{res.sha}`, "
        f"OSM data as of {cfg.raw['osm']['osm_base']}",
        f"- Traffic lights in the final network: **{len(res.checks)}**, "
        f"compliant (signal checks): **{len(ok)}/{len(res.checks)}**",
        "",
        "## Pilot intersections (one joined junction, one controller each)",
        "",
        "| Contract id | Name | Junction (stage 1) | Links | Green phases |",
        "|---|---|---|---|---|",
    ]
    for cid, nid in res.pilots.items():
        c = res.checks[cid]
        lines.append(
            f"| {cid} | {cfg.raw['pilot'][cid]['name']} | `{nid}` | {c.n_links} | "
            f"{c.n_greens} |"
        )
    lines += ["", "## Traffic-light rules applied", ""]
    lines.append(
        f"- Controllers merged (signalised nodes < {cfg.raw['tls_rules']['merge_within_m']}"
        f" m apart): {len(res.rules.merged)}"
    )
    for tl, members in res.rules.merged:
        lines.append(f"  - `{tl}` <- {', '.join(f'`{m}`' for m in members)}")
    lines.append(
        f"- Single-phase lights unset (no conflicting vehicle streams): "
        f"{len(res.rules.unset)}: {', '.join(f'`{t}`' for t in res.rules.unset) or '-'}"
    )
    drops = [(t, d) for t, p in res.plans.items() for d in p.dropped]
    lines.append(f"- Near-duplicate green states dropped: {len(drops)}")
    for t, (d, k) in drops:
        lines.append(f"  - `{t}`: dropped `{d}` (kept `{k}`)")
    fixes = [(t, f) for t, p in res.plans.items() for f in p.fixes]
    lines.append(
        f"- Conflicting greens resolved (G->g where the right-of-way matrix makes the "
        f"link yield, else red in that phase): {len(fixes)}"
    )
    for t, f in fixes:
        lines.append(f"  - `{t}`: {f}")
    syn = sorted(t for t, p in res.plans.items() if p.source == "synthesized")
    lines.append(
        f"- Plans synthesized by approach groups (fewer phases than netconvert's): "
        f"{len(syn)}: {', '.join(f'`{t}`' for t in syn) or '-'}"
    )
    lines += [
        "",
        "## Signal checks (every light)",
        "",
        "| Light | Plan | Links | Greens (s) | G/G conflicts | Unyielded overlaps | "
        "Unserved lanes | Timing |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for t in sorted(res.checks, key=lambda t: (t not in cfg.raw["pilot"], t)):
        c, p = res.checks[t], res.plans.get(t)
        lines.append(
            f"| `{t}` | {p.source if p else '-'} | {c.n_links} | "
            f"{', '.join(map(str, p.green_s)) if p else c.n_greens} | "
            f"{len(c.gg_conflicts)} | {len(c.unyielded)} | {len(c.unserved_lanes)} | "
            f"{'; '.join(c.timing) or 'ok'} |"
        )
    lines += ["", "## Corridor", ""]
    for name, r in res.corridor["routes"].items():
        lines.append(
            f"- **{name}**: {r['length_m'] / 1000:.2f} km, {len(r['edges'])} edges, "
            f"lights {len(r['agents_in_order']) + len(r['background_lights'])} "
            f"(background: {', '.join(r['background_lights']) or '-'}); "
            f"streets: {' → '.join(r['streets'])}"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--config", default="ai/sim_fixtures/osm_alsancak_v1/build_config.yaml")
    p.add_argument("--download", action="store_true", help="fetch a fresh OSM extract first")
    args = p.parse_args(argv)
    cfg = load_config(args.config)
    res = build(cfg, fresh_download=args.download)
    text = report(res, cfg)
    (cfg.generated_dir / "build_report.md").write_text(text, "utf-8")
    bad = [t for t, c in res.checks.items() if not c.ok]
    print(f"built {cfg.net_out}: {len(res.checks)} lights, {len(bad)} failing signal checks")
    for name, r in res.corridor["routes"].items():
        print(f"  {name}: {r['length_m'] / 1000:.2f} km, streets {' -> '.join(r['streets'])}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
