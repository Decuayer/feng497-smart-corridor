# osm_alsancak_v1: PLACEHOLDER OSM fixture of the Alsancak–Konak corridor

> **PLACEHOLDER**, AI-side fixture for development and relative comparisons, not the real
> digital twin (that belongs to `simulation/`). v0 (`osm_alsancak_v0`) is unchanged.
>
> Map data © OpenStreetMap contributors, available under the
> [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
> `osm.net.xml.gz` and the files derived from it are a Derivative Database of OSM data
> and are shared under the same licence.

## Rebuild (one command)

```bash
python ai/scripts/build_osm_v1.py --config ai/sim_fixtures/osm_alsancak_v1/build_config.yaml
python ai/scripts/build_osm_v1.py --download   # fetch a fresh extract first (then update sha256)
```

- Input: the raw extract `data/raw/osm/alsancak_v1/alsancak_v1_bbox.osm.xml.gz`
  (gitignored; Overpass `osmGet.py`, bbox W 27.1216 / S 38.4123 / E 27.1584 / N 38.4437,
  OSM data as of 2026-12-10T10:29:21Z, sha256 recorded in `build_config.yaml`; the build
  refuses a different file).
- All settings live in `build_config.yaml`; every manual decision is a patch in
  `patches/` (only `nodes.nod.xml`: the junction joins). No hand edits of outputs.
- The build is deterministic: rebuilding changes only the "generated on" comments.
- `IZUM_COUNTS_PATH` (see `.env.example`) recomputes the IZUM medians of the
  morning-peak scenarios; without it the committed `generated/*_counts.xml` are used.

## Pipeline (`corridor_ai.netbuild.osm_v1`)

1. netconvert OSM import with the join patch, then netconvert's joins + the patch are
   extended so no node hangs on a pilot/signalised junction by an edge < 10 m
   (`generated/joins.nod.xml`); repeated until stable.
2. Traffic-light rules: signalised nodes < 25 m apart share one controller; the six
   pilot junctions get their contract id as TLS id; single-phase lights are unset
   (`generated/tls_assign.nod.xml`).
3. Every program is rebuilt (`generated/tllogic.tll.xml`): netconvert's greens, or a
   plan synthesized from approach groups when it has fewer phases
   (`corridor_ai.netbuild.synth`); conflicting greens resolved against the
   right-of-way matrix; near-duplicate phases dropped; green 10–60 s (90 s cycle,
   equal split), yellow 3 s, all-red 1 s, built with the PhaseMachine's transitions.
4. Corridor routes (`corridor.yaml`) through the six pilots in order, both directions.
5. Demand: PLACEHOLDER random background trips (`osm.passenger.trips.xml`, seeded) and
   two IZUM-calibrated morning peaks: background + a routeSampler top-up on two count
   edges. Candidate routes are the fastest boundary-to-boundary paths on arterials
   (trunk–tertiary + links), so the top-up is through traffic and does not cut
   through side streets.

`generated/build_report.md` lists every merge, unset, dropped phase and conflict fix.

## Scenarios (`ai/configs/fixtures.yaml`)

| Fixture | Demand |
|---|---|
| `osm_alsancak_v1` | background trips only |
| `osm_corridor_v1` | background + 300 veh/h through per direction + 100 veh/h cross per approach (same rates as v0's `osm_corridor`; scale 1.0 ≈ v0) |
| `osm_corridor_v1_am_peak` | calibrated morning peak: background + top-up to the IZUM **07:30–08:30** medians (3252 / 1734 veh/h) |
| `osm_corridor_v1_am_peak_stress` | **STRESS TEST**: the busiest hour, IZUM **08:30–09:30** medians (3962 / 1890 veh/h) |

Both morning peaks saturate the boundary entries that feed Fevzi Paşa Blv. (about 1,700 /
2,300 vehicles still waiting to enter after 1 h under fixed time; no gridlock, ≤ 6
teleports in 5 seeds). Use them to compare controllers under saturation.

## Control modes (`env.control_mode`)

`six` (default, 6 agents), `corridor` (+ every light on a corridor route, 12 agents),
`network` (every light, 24 agents). The six named intersections stay the KPI points;
the emergency green wave uses every controlled light on the EV route. See
`validation/phase5.md`.

## Pilot intersections (DRAFT mapping, to be confirmed by `simulation/`)

| Contract id | Junction | Note |
|---|---|---|
| alsancak_station | Şair Eşref Blv. × Talatpaşa Blv. (A1) | relocated from v0 (DRAFT) |
| lozan | Lozan Meydanı | square modelled as one joined junction |
| montro | Montrö Meydanı | square modelled as one joined junction |
| basmane | 9 Eylül Meydanı | square modelled as one joined junction |
| cankaya | Gazi Blv. × Şair Eşref Blv. | 14 OSM nodes joined |
| konak_pier | Gazi Blv. × Cumhuriyet Blv. (K1) | relocated from v0 (DRAFT) |

## ASSUMPTIONS and limitations

- ASSUMPTION: untagged urban arterials 50 km/h; OSM `maxspeed` wins.
- ASSUMPTION: squares (Lozan, Montrö, Basmane) and Çankaya are one joined signalised
  junction each; real controllers may be split.
- ASSUMPTION: signal programs are synthesized (equal split, 90 s cycle), not the
  municipality's timings.
- No approach at a light has OSM `turn:lanes`: every lane-to-movement assignment is
  netconvert's guess and **needs an imagery check** (`validation/lane_audit_*.csv`).
  Inside the joined squares netconvert labels some reversals (turns > 140°) as right
  turns from the leftmost lane; the audit counts them as reversals (no lane
  crossings remain).
- Gazi Blv. is one-way westbound, so `konak_to_alsancak` zig-zags (3.54 km) via
  Gazi Osman Paşa, Hürriyet and Fevzi Paşa Blv.
- IZUM: only morning-peak counts exist for these directions (no evening counts:
  LIMITATION). The count stations are not located; ASSUMPTION mapping
  "Fevzipaşa" → `649742760#0` (Fevzi Paşa Blv. eastbound), "Alsancak" →
  `1557925054#2` (Cumhuriyet Blv. northbound, on its continuous chain); "Marina" is
  not mapped.
- Background demand is random (not O/D-calibrated).

## Validation

`python ai/scripts/validate_osm_v1.py` writes `validation/report.md` (structure, signal
checks of every light, lane audit, 5-seed health v0 vs v1 and the morning peaks).
`validation/phase5.md`: control modes, smoke evaluation, checkpoint transfer, training
estimates.
`python ai/scripts/screenshots_osm_v1.py` writes `docs/` (sumo-gui views of the six
pilots, per-approach close-ups with lane arrows and TLS link indices, `overview.png`,
`lights.md`).
