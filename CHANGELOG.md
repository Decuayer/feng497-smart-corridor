# Changelog

All notable changes to this repository. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [0.2.0] – release date to be set

<!-- On the release day, replace "release date to be set" with the date (YYYY-MM-DD), before tagging v0.2.0. -->

### Added: final delivery
- **Mobile:** the Flutter operator app (#41): live state, map, control with confirmation, alerts, routes; Turkish and English; pilot areas; CI builds the APK.
- **Simulation:** `izmir_twin_v3`, a larger network for realistic queue lengths. It did not validate better than v2, so v2 stays the basis for ranking strategies ([ADR 0014](docs/decisions/0014-twin-v2-stays-official.md)). Scenario `pm_normal` with the corrected evening factor (0.851).
- **Pilot areas:** Konak south-west and Yeşilyurt – Köstence, built from a configuration file; results on held-out seeds; selector in the dashboard and the app ([ADR 0013](docs/decisions/0013-pilot-areas-as-recordings.md), [guide](docs/adding_a_pilot_area.md)).
- **AI:** S1-fair, a max-pressure variant meant to protect side streets (it misses that goal); a learned choice of lights; green-wave variants; results v3.0 on fresh seeds (972 runs, 0 safety violations): the learned choice of lights has the least delay in both peaks, max-pressure is next, S1-fair loses its gain (`ai/reports/results_v3.0/`).
- **Edge:** seven more cameras counted (ten minutes each, `edge/reports/flows/`); nine cameras without a picture are marked offline at the source; the afternoon recording at Tekel was cut short by the server after 6.7 min; recall of the live and the offline model under synthetic night, rain and fog on 369 real test photos (`edge/reports/detection/REPORT.md`); annotated and blurred camera video; a page to recount a window by hand.
- **Dashboard:** the whole interface in Turkish, not only the tab names (`dashboard/src/lib/tr/`); a test fails when a component text has no Turkish entry.
- **Evidence:** `make evidence` builds figures, tables, videos, the deck and the report chapter; `scripts/check_numbers.py` traces the numbers in the documents to result files, also in CI; `scripts/soak.py` runs the demo for an hour under load.

### Fixed (final delivery)
- "Evening peak" of results v2.0 is an overload about a third above the normal evening (factor 1.14 instead of 0.851). The runs are unchanged; the texts now call it an overload.

### Added: congestion study and recommendation (simulation only)
- **Simulation:** digital twin `izmir_twin_v2` asks for 100 % of the peak demand (morning: counted; evening: morning counts scaled by the daily profile) without locking up (16 documented network fixes); peak, incident, event and off-peak scenarios; validation report with met and unmet targets ([ADR 0010](docs/decisions/0010-twin-v2-full-demand.md)). Street measures (bus bays, turn bans, new signals) as variants. A camera count can now also lower the simulated demand.
- **AI:** one strategy portfolio ([ADR 0012](docs/decisions/0012-strategy-portfolio.md)): re-timed and actuated plans, max-pressure, DQN and IPPO retrained, congestion-aware MARL, spillback guard, perimeter gating; congestion KPIs (total delay with vehicles that cannot enter, MFD, level of service, spillback); registered evaluation plan, paired statistics with Holm correction, results v2.0 and an options appraisal.
- **Live demo:** strategy, demand, incident and emergency controls, a shadow baseline in lock-step, and measured performance numbers ([ADR 0011](docs/decisions/0011-live-control-and-shadow-baseline.md)).
- **Dashboard:** Live control, Congestion and System performance show only values of the running stack; Results with scorecard, options and 95 % CIs; before/after replay of the peak hour.
- **Edge:** counting accuracy measured against a hand count; a stronger model for offline counts; one detection model per class, so ambulance detection no longer costs accuracy on cars.
- **Docs:** [recommendation to the municipality](docs/congestion/RECOMMENDATION.md) (Turkish: `presentation/recommendation_tr.md`).

### Fixed (congestion study)
- The ambulance recording for the dashboard pre-cleared only the six pilot lights, unlike the live demo, and mixed two approaches of one light.
- Camera transitions of the same second are logged in the order they happened.
- Simulated detector `inference_ms` is no longer shown as edge latency.

### Added: presentation-ready demo (simulation only)
- **Simulation:** digital twin `izmir_twin_v1` (OSM network, IZUM-calibrated demand, ESHOT buses, incident) with one-command build and a validation report; route files sorted by departure (an unsorted file had silently lost about 60 % of the demand). `corridor_twin camera <session>` builds camera-calibrated scenarios with GEH per 5-min bin ([ADR 0008](docs/decisions/0008-camera-flows-calibrate-twin-demand.md)). Handoff: `simulation/HANDOFF.md`.
- **AI:** DQN and IPPO retrained on the twin (3 seeds each); results v1.0 (`ai/reports/results_v1.0/`) with a plain-language summary, a scorecard against the proposal, Webster saturation-flow sweep, green-wave variants selected on training seeds, and the measured empty-corridor ceiling (34 % at normal demand). Runtime control of the bridge: controller switch at a phase boundary, scenario, speed, dispatch, reset ([ADR 0009](docs/decisions/0009-runtime-control.md)). Live twin mode: the backend's stored camera bins set the simulated demand on the camera's lanes, never the signals; isolation tests in unit and SUMO suites.
- **Edge:** tracking and per-lane count lines (`flow` block), detection fine-tune with ambulances (AP50 0.85), ONNX/CoreML exports and latency benchmark, guarded live runs with a minute budget (`--budget-id`). Handoff: `edge/docs/HANDOFF_detection.md`.
- **Dashboard:** tabs Overview, Live control, Before / after (replay), Green wave (time–space), Camera → twin, Results; English/Turkish; light/dark/system theme.
- **Integration:** `make demo`, `demo-check`, `demo-stop`, `demo-data`, `demo-live-camera`, `checkpoints`, `presentation`; configurable ports and project name; e2e control tests; `presentation/` pack (figures, Turkish demo script, slide outline, summary).

### Fixed
- Fake snapshot cameras report their real rate; e2e dashboard URL and broker port configurable; `v1b.py` parses the same under black 25 and 26 (G18).
- `sumo-data` pinned to the `eclipse-sumo` version (G19); compose `CAMERA_MAX_TRACKED` 150 (G20); fleet pause on stream drops (G21).
- Green-wave time–space distance measured like the light positions (the line had run about 0.6 km ahead).
- A demo on non-default ports now reaches its own backend (API URL and CORS follow the ports).

### Added: camera fleet and pilot expansion analysis (DRAFT, observability only)
- **Edge:** `fleet`, `fleet-plan`, `fleet-kill`, `fleet-snapshots` and `probe ramp`. Every usable IZUM camera through one shared connection budget (default 1): `tekel-meydani` as a stream, the others as 3-picture snapshot visits, at most one per camera per minute, priority-weighted fair rotation, reference-camera attribution of failures, global pause after a drop, kill switch (closes all within 2 s). A budget above 1 needs a ramp test report, never above 3. One batched detector; whole-picture counts for cameras without lanes. Fleet preview grid and detail pages on 127.0.0.1. `configs/fleet_plan.yaml` (generated). [ADR 0007](docs/decisions/0007-camera-fleet.md).
- **Contracts (DRAFT, still v0.2.0):** optional `sampling` on `camera_observation` and `camera_health`, optional whole-picture `stopped`; lane `stopped` and `queue_m` may be `null`. `registry/cameras.json` lists every enabled camera with a position (65), with `sampling` and `priority_tier`.
- **Backend:** per-camera freshness (`CAMERA_STALE_K`), `GET /cameras` filters, `camera_batch` WebSocket events, aggregated camera log events (`CAMERA_LOG_AGGREGATE`), `CAMERA_MAX_TRACKED` 50 → 150, demo and `fake_camera.py` fleets (`DEMO_CAMERA_FLEET`, `DEMO_SNAPSHOT_INTERVAL_S`, `--fleet`, `--snapshot-every`).
- **Dashboard:** all cameras on the map (clustered when zoomed out; stream, snapshot and unmapped styles), "Camera fleet" table with filters, sorting and paging, pilot-candidates layer, "n/a" for values that could not be estimated.
- **Pilot expansion:** `edge/scripts/pilot_candidates.py` and [`edge/reports/pilot_candidates/`](edge/reports/pilot_candidates/README.md): 193 signalised OSM junctions ranked (weights decided by Demir, sensitivity check), corridor extensions and separate clusters, SUMO boxes for Öykü, a DRAFT intersections proposal (not applied) and a decision memo. Based on the 2026-12-11 probe only.
- **Docs:** ADR 0007, runbook (fleet run, kill switch, ramp test), edge, backend, dashboard and contracts READMEs.

### Added: live IZUM camera observability (DRAFT, read-only)
- **Contracts:** v0.2.0 `camera_observation` and `camera_health` schemas in `shared/contracts/schemas/v0.2/`, moved from `edge/contracts/`. They add bounds, titled nested types and `source: live_izum | synthetic`. The topics are `edge/cameras/{camera_id}/observation|health`. Also new: invalid examples that the validator must reject, and `registry/cameras.json` with its schema and generator (`edge/scripts/export_camera_registry.py`). `tekel-meydani` → Alsancak Station is the verified mapping.
- **Edge:** publishes `schema_version: 0.2.0` and validates against the shared schemas. The stub detector and the fake server mark their output `synthetic`.
- **Backend:** `CameraStore`, kept apart from the intersection state. Camera messages are checked against the topic, the provenance and the schema, and every limit is bounded. A camera is STALE after `CAMERA_STALE_AFTER_S` without an observation. One `sensor_offline`/`sensor_online` pair is logged per outage. REST: `GET /cameras`, `/cameras/{id}`, `/cameras/{id}/history`. WebSocket events: `camera` and `camera_health`, plus `cameras` in the snapshot. Camera metrics are under `/metrics` → `cameras` and `corridor_camera*`. New settings: `CAMERA_STALE_AFTER_S`, `CAMERA_HISTORY_LEN`, `CAMERA_MAX_TRACKED`, `CAMERA_WS_MAX_HZ`, and `DEMO_CAMERA_OUTAGES` (demo mode).
- **Simulators:** `backend/simulator/fake_camera.py` adds the `camera-simulator` service and `fake-camera` in the `demo` and `bench` profiles. The `simulator` broker account may now write the two camera topics.
- **Dashboard:** a "Live cameras" card, a "Live camera vs simulation" panel and camera markers on the map. Values that are not current show as "last known". "n/a – not detectable" replaces null class counts. The page opens one WebSocket, shared by `useTrafficStream` and `useCameraStream`.
- **Tests:** backend camera tests (isolation, dispatch, limits, stale state, REST/WS, ACL); dashboard tests (reducer, labels, stale logic, pairing, the shared socket, WCAG AA contrast); `integration/e2e/test_cameras.py` (path, outage, isolation).
- **Docs:** [ADR 0006](docs/decisions/0006-live-camera-observability.md), the runbook (live cameras, `corridor_edge run --live` against the compose broker), and the backend, dashboard, edge and contracts READMEs.

### Changed
- **Dashboard:** texts that called simulated data "live" or "counted by the edge cameras" now say "simulation". Badges and muted text now meet WCAG AA contrast.

### Compatibility
- The backend rejects camera messages from edge builds that still send `schema_version: 0.1.0-draft`.
- Consumers of `camera_observation` must accept `null` in lane `stopped` and `queue_m` (camera fleet; backend and dashboard do).

## [0.1.0] – 2026-11-30 · AI module MVP (TASK-301, 302, 303)

> All results are **relative improvements on placeholder fixtures (`toy_corridor`, `osm_corridor`), not the real digital twin**. The LLM results come from synthetic logs.

### Added (`ai/`)
- **Signal-control layer (301a):**
  - phase machine and independent safety monitor (min green 10 s, max green 60 s, yellow 3 s, all-red 1 s);
  - fixed-time and Webster baselines;
  - PettingZoo environment, and a drift regression test (0 mismatches).
- **MARL (301b):** IPPO with parameter sharing (3 seeds) and Double DQN, with an evaluation over 3 demand levels.
  - DQN matches Webster on toy and beats it at peak demand (−6.1 % waiting).
  - On the OSM placeholder both policies beat fixed-time at scale 0.7, and DQN also at 1.0 (−15.4 %).
  - DQN is the main MARL controller.
- **Emergency green corridor (302):** route look-ahead, queue flushing and arbitration over the base controller, with a hold budget and recovery measurement.
  - ≥ 50 % EV transit improvement against fixed-time at peak demand (50.7 %; 53.0 % with yielding).
  - Normal demand is borderline (48.6–48.8 %).
  - Against MARL the gain is capped by a physical ceiling of about 31 %.
  - Status: partially met.
- **Forecasting (303):** 15-min density forecast with a rolling-origin backtest on IZUM-calibrated simulated detectors.
  - GBM beats naive, seasonal-naive and ETS (MAE 1.77 vs 2.35 naive).
  - Supplementary IZUM day-ahead check on real counts: GBM MAPE 14.4 %.
- **LLM decision support (303):** grounded briefings from `system_log_event` logs, built from a fact sheet, a grounding validator, a retry and a template fallback.
  - Providers: template, local Ollama and an OpenAI-compatible endpoint.
  - With `qwen3:4b-instruct` (local): incident recall 32/32 and 0 ungrounded items over 20 synthetic scenarios.
- Contract messages for `signal_command`, `emergency_request` and `system_log_event` (DRAFT schemas in `shared/contracts/`).
- 169 tests: 145 unit tests run in CI, 24 SUMO integration tests.

### Safety
- 0 safety violations and 0 drift in every evaluation run of every safety-enforcing controller.

### Known limitations and open items
- [#4](https://github.com/Decuayer/feng497-smart-corridor/issues/4): preemption-induced gridlocks on OSM; the spillback guard ships off. Must be solved on the real network.
- IPPO retraining on 1-hour episodes is deferred: the current IPPO policies gridlock OSM over 3600 s.
- Webster saturation flow is uncalibrated (1800 veh/h/lane, ASSUMPTION); requested from Ayça.
- Incident-aware forecast alerts are open (forecast-alert recall 0.07).
- NICE items are not done: MAPPO and neighbour-observation ablations, reward sweep, TCN, compensation-round recovery, longer DQN training.
- DRAFT contracts and fixture mappings await teammate confirmation (see `ai/README.md`, "Requests to teammates").
