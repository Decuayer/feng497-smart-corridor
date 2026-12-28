# Handoff: digital twin izmir_twin_v1 (for Öykü)

Built by Demir (with Claude Code) on 2026-12-18 for the presentation, in your module with the
team's authorisation. Everything here is yours to change; this note says what exists, why it
was done this way, and what is open. Rebuild and checks: [README.md](README.md).

## What was built

1. **Network** (`network/izmir_twin_v1/`). The OSM extract of 2026-12-10 (pinned sha256),
   converted by the stages that the AI-side `osm_alsancak_v1` build already had (reused from
   `ai/src/corridor_ai/netbuild/osm_v1.py`, not copied): junction joins (one junction and one
   controller per pilot intersection), absorption of short links, controller assignment,
   rebuild of every light's program from its distinct green states, conflict checks.
   Twin-specific: three patch files.
   - `patches/nodes.nod.xml`: the joins (Montrö and 9 Eylül are roundabouts in OSM and
     Lozan has only pedestrian signals: each square is modelled as one signalised junction).
   - `patches/connections.con.xml`: no left turn from Talatpaşa's median lane into Ziya
     Gökalp Blv. at Alsancak Station. OSM has a dedicated 1-lane slip road for that
     movement and the Tekel camera shows it beside the two Talatpaşa lanes.
   - `patches/edges.edg.xml`: the slip road (OSM way 634192220, no name) is named
     "Ziya Gökalp Blv. link".
2. **Signal plans**: Webster per light from the AM design-hour lane flows (saturation flow
   1,800 veh/h/lane, 4 s lost time per phase, cycle 40–120 s, greens 10–60 s, yellow 3 s,
   all-red 1 s). **ASSUMPTION: estimated, not field plans.** `generated/webster.json` lists
   cycle, greens and the flow ratios; lights where the design flows exceed capacity are
   marked `capped`.
3. **Demand**: a cordon O/D model. Every route enters and leaves at the network boundary.
   - Entry rates: lanes × class rate (900/700/500 veh/h/lane for primary-trunk, secondary
     and tertiary), × the load of the observed IZUM points (capped at 1), × the hour profile
     (PM 1.14 and evening 0.43 of AM, from Anadolu Cd.). Local streets cut by the box get
     10–20 veh/h/lane.
   - routeSampler then picks routes so that the entries and the two IZUM points (Cumhuriyet
     Blv. "Fevzipaşa" → Fevzi Paşa Blv. eastbound, "Alsancak" → Cumhuriyet Blv. northbound;
     the mapping is the earlier ASSUMPTION) are matched. The routes are written as Poisson
     flows, so SUMO's `--seed` changes arrivals and `--scale` the level.
   - ESHOT buses: lines that end in the centre, grouped by the corridor they use (keywords in
     the route description), with the weekday departures in the hour. The timetable file
     repeats each line's table several times; only unique times are counted.
4. **Network-capacity factor** (`demand.entry_scale` in `build_config.yaml`, chosen by
   `python -m corridor_twin scan`). At the full assumed entry load the twin gridlocks even
   in the evening hour (thousands of teleports, half the vehicles never enter). The factor
   is the largest one that runs without gridlock. A second factor, `demand.observed_scale`,
   sets the share of the IZUM counts (chosen by `scan --knob observed`). Current values:
   entry am 0.15 / pm 0.15 / off-peak 0.38, observed 0.25 / 0.25 / 0.5. **This is the main
   weakness of v1**: see the validation report for what it means for the GEH and travel-time
   targets.
   - Every route file is sorted by departure (`scenarios.sort_by_depart`). SUMO reads route
     files incrementally; an unsorted file silently loses vehicles (fixed 2026-12-18, the
     validation report explains the effect). Keep this when adding demand sources.
5. **Scenarios** (`scenarios/izmir_twin_v1/`): base, am_peak, pm_peak, incident_sair_esref,
   emergency. Each has `.sumocfg`, gzipped routes and a `scenario.yaml` (hour, warm-up 900 s +
   1 h, seeds). The incident is a broken-down vehicle stopped on one lane of Şair Eşref Blv.
   for 20 min; it sits in the routes file, so every consumer sees it.
6. **TraCI layer** (`traci/twin_traci/`): `TwinSim(scenario, seed)` with step, lane metrics,
   signal info and `control(tls)`, which hands a light to corridor_ai's PhaseMachine (the
   safety layer). There is no raw set-phase method on purpose.
7. **Contracts**: `shared/contracts/registry/lane_map.json` and `phase_plans.json` are now
   exported from the twin (`ai/scripts/export_contract_registry.py`, DRAFT v0.3.0).
   - Approach names: on a shared side, the main arm keeps the plain name. Talatpaşa at
     Alsancak Station is now `north_east_1/2` and the slip road `north_east_2_1`; it was the
     other way round.
   - Each lane carries its street name. The TLS ids of all 24 lights are unchanged from
     osm_alsancak_v1.
8. **ai/ fixture**: `izmir_twin_v1` (base), `_am_peak`, `_pm_peak`, `_incident` in
   `ai/configs/fixtures.yaml`; the ai Docker image copies `simulation/network` and
   `simulation/scenarios`.

9. **Camera-calibrated scenarios** (`tools/corridor_twin/camera.py`, ADR 0008), new
   2026-12-18: `python -m corridor_twin camera ../data/raw/tekel_flows/<session>` (after
   `corridor_edge flows` counted the session) builds `camera_calibrated_<date>_<session>`. The
   two twin edges seen by `tekel-meydani` (Talatpaşa inbound `1304275014`, Ziya Gökalp link
   `634192220`, from the contract lane map) follow the measured 5-min flows; every other
   entry keeps the IZUM profile of the hour. `calibration.json` in the scenario folder holds
   the GEH per 5-min bin, the share of the demand set by the camera and the assumptions.
   The ai side loads such a scenario as fixture `izmir_twin_v1_camera_calibrated_*`, and
   `set_scenario` accepts its name. Camera numbers only set how many vehicles enter; they
   never reach a controller.
   - ASSUMPTION worth checking: the measured flows are imposed unscaled (`--scale 1.0`)
     because the twin already carries about 1,000 veh/h on Talatpaşa inbound at the am hour,
     while the cordon counts are scaled by `observed_scale`.
   - The twin keeps its fixed vehicle mix; the measured classes are only reported.

## Design decisions (and why)

| Decision | Why | Alternative left open |
|---|---|---|
| Reuse ai's netbuild stages instead of moving them | They carry the safety checks (conflicting greens, the PhaseMachine's transition states). Moving them would break the reproducibility of the earlier v1 results. | Move `netbuild` into `simulation/tools` once ai no longer needs the v1 rebuild |
| routeSampler, not od2trips/flowrouter | The observations are edge counts at a few points; there is no TAZ or O/D survey (od2trips), and flowrouter needs counts on all entries and exits | od2trips once a zone system exists |
| Cordon model (no trips inside the area) | Trips from the Kemeraltı street grid and from inner arterial edges deadlocked at priority junctions or could not be inserted | Parking/zone origins with explicit capacity, once junction capacity is better |
| One Webster plan for all hours | Field plans unknown; one plan is the usual baseline | Time-of-day plans; the real Alsancak cycle from the Tekel recordings (Phase 4) |

## Open points (ordered)

1. **Capacity gap.** The OSM-built junctions carry far less than the real streets. Next steps:
   check lane counts and turn lanes at the large joined squares (Çankaya, Basmane, Konak);
   enable `junctions.minimal` / internal-lane tweaks; then raise `entry_scale` and re-run the
   validation.
2. Field signal plans from the municipality (replace Webster).
3. More count points: IZUM Marina direction (location of the count station), the Tekel camera
   flows (`camera_calibrated_*`, Phase 4), and more cameras with ROI.
4. Travel-time validation: only the Konak end of Marina Kavşağı ↔ Konak Pier lies in the
   network. Probe data inside the box would help.
5. Pedestrians and the tram are not modelled.
6. The Marina direction of the IZUM station is not mapped.
