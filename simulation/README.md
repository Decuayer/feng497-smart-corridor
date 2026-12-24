# simulation/: Digital twin (SUMO)

- **Owner:** Öykü Doğa Dabak (CE). Built on 2026-12-18 by Demir for the presentation (authorised
  work in this module); see [HANDOFF.md](HANDOFF.md) for the handover.
- **Status:** **`izmir_twin_v2` is the official twin** (demo, results v2.0 and v3.0). `izmir_twin_v3` is larger and
  did not validate better ([ADR 0014](../docs/decisions/0014-twin-v2-stays-official.md)); `izmir_twin_v1` stays for results v1.0.
  Pilot areas `izmir_pilot_a` and `izmir_pilot_b` come from configuration files ([guide](../docs/adding_a_pilot_area.md)). Validation only in simulation; nothing here talks to a real
  controller.

## `izmir_twin_v2`: the peaks at 100 % of the counts

v1 locked up above about a quarter of the counted peak traffic. v2 asks for all of it and stays alive
([ADR 0010](../docs/decisions/0010-twin-v2-full-demand.md)). The streets serve 87–89 % of the two morning
counts, so the GEH target is **not met** in the peaks; it is met off-peak. All targets, met or not:
[validation/REPORT_v2.md](validation/REPORT_v2.md).

| Part | Where |
|---|---|
| Network, and every change to the map data with its reason | `network/izmir_twin_v2/`, [FIXES.md](network/izmir_twin_v2/FIXES.md) |
| Scenarios | `scenarios/izmir_twin_v2/`: `am_peak_100`, `pm_peak_100`, `_110`, `_120`, `pm_incident`, `pm_emergency`, `event_kordon`, `offpeak`, `camera_calibrated_*` |
| Street measures (bus bays, turn bans, new signals) | `python -m corridor_twin --twin izmir_twin_v2 measures`; not committed, rebuilt on demand |

```bash
python -m corridor_twin --twin izmir_twin_v2 build [--check]
python -m corridor_twin --twin izmir_twin_v2 validate                 # seeds 3000-3004
python -m corridor_twin --twin izmir_twin_v2 camera ../data/raw/tekel_flows/<session>   # seeds 3000-3002
```

Seeds 1000–1011 belong to the final evaluation (`docs/congestion/evaluation_plan.md`); do not use them here.

## `izmir_twin_v1`

The first SUMO twin of the Alsancak–Konak pilot area, built from OpenStreetMap in one command. It
replaced the AI-side placeholder networks (`ai/sim_fixtures/osm_alsancak_v*`); results v1.0 use it
(ai fixture `izmir_twin_v1*`).

| Part | Where | Method (decisions marked ASSUMPTION in the files) |
|---|---|---|
| Network | `network/izmir_twin_v1/twin.net.xml.gz` | OSM extract pinned by sha256 → netconvert stages 1–3 of the osm_alsancak_v1 pipeline (joins, one controller per pilot intersection, conflict checks), + patches in `network/izmir_twin_v1/patches/` |
| Signal plans | in the network; `generated/tllogic.tll.xml`, `generated/webster.json` | Webster on the AM design-hour lane flows, green 10–60 s, yellow 3 s, all-red 1 s. **ASSUMPTION: estimated, not field plans.** |
| Demand | `scenarios/izmir_twin_v1/*/*.rou.xml.gz` | Cordon O/D: boundary entries at lanes × class rate × the load of the IZUM count points × hour profile × network-capacity factor; routeSampler picks routes so entries and IZUM points match, written as Poisson flows; ESHOT buses from the weekday timetable |
| Scenarios | `scenarios/izmir_twin_v1/` | `base` (weekday off-peak), `am_peak`, `pm_peak`, `incident_sair_esref` (one lane blocked 20 min), `emergency` (ambulances + fire trucks on the 3 km corridor); `camera_calibrated_*` from the Tekel camera (edge/) |
| TraCI layer | `traci/twin_traci/` | start/stop with scenario and seed, step, lane metrics, lights only through corridor_ai's PhaseMachine |
| Validation | `validation/REPORT.md` | GEH per count point and 15-min interval, segment speeds vs IZBB travel times, teleports/backlog |

Map data © OpenStreetMap contributors, ODbL 1.0 — see
[network/izmir_twin_v1/ATTRIBUTION.md](network/izmir_twin_v1/ATTRIBUTION.md).

## Commands (in `simulation/`, with the ai venv: it has SUMO and corridor_ai)

```bash
export PATH="$PWD/../ai/.venv/bin:$PATH"                 # or your ai environment
export SUMO_HOME="$(python -c 'import sumo; print(sumo.SUMO_HOME)')"
export PYTHONPATH=tools:traci

python -m corridor_twin build            # network, plans, demand, scenarios (~20 s)
python -m corridor_twin build --check    # rebuild in .cache/check and compare with the committed files
python -m corridor_twin scan             # network-capacity factor per hour (~20 min)
python -m corridor_twin validate         # GEH / travel times / teleports -> validation/results.json
python -m corridor_twin camera ../data/raw/tekel_flows/<session>   # camera-calibrated scenario + GEH (ADR 0008)
sumo -c scenarios/izmir_twin_v1/am_peak/am_peak.sumocfg --seed 1000      # any scenario, headless
sumo-gui -c scenarios/izmir_twin_v1/base/base.sumocfg                    # with the GUI

python -m pytest tests -m "not sumo"     # unit tests (CI, Python >= 3.10, no SUMO)
python -m pytest tests                   # + SUMO tests; TWIN_BUILD_CHECK=1 adds the rebuild check
```

Inputs that are not committed (see `data/README.md`): the OSM extract
`data/raw/osm/alsancak_v1/alsancak_v1_bbox.osm.xml.gz`, `data/raw/izbb-izum-anaarter-arac-sayim-guncel.xlsx`
(or `IZUM_COUNTS_PATH`), `data/raw/izbb-hiz-sure-verileri.xlsx`, `data/raw/eshot-otobus-hatlari.csv`,
`data/raw/eshot-otobus-hareketsaatleri.csv`.

## Interfaces

- **Produces:** the network and scenario files at the stable paths above; the six pilot TLS ids
  equal their contract ids (`shared/contracts/intersections.yaml`); the corridor routes
  (`network/izmir_twin_v1/corridor.yaml`, `konak_to_alsancak` is the emergency KPI route); the
  lane map and phase plans in `shared/contracts/registry/` (exported by
  `ai/scripts/export_contract_registry.py` from the twin, DRAFT).
- **Consumes:** OpenStreetMap, IZUM counts, IZBB travel times, ESHOT timetables, and (Phase 4)
  the Tekel camera flows from `edge/`.
