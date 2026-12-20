# Gap register: proposal and team decisions vs. the current state

Task: make the project presentation-ready (branch `feat/integration-presentation-ready`).
Started 2026-12-18 (Phase 0). Status column is updated at the end of every phase; the final
status is in the last column.

Action: **do** = closed in this task, **partial** = partly closed, **slot** = a labelled slot for
the owner in the presentation, **out of scope** = noted only.

| Id | Area | Gap | Impact on the presentation | Owner | Action | Evidence (Phase 0) | Final status |
|---|---|---|---|---|---|---|---|
| G1 | edge | No vehicle **flow** counting from the cameras: only presence per frame and a rough "stopped" estimate | The story "how many vehicles pass" cannot be told | Nihat (authorised: Demir) | do (Phase 2) | `edge/docs/live_vision.md` "Lanes and queues": stopped = IoU 0.6 between pictures, "this is not tracking" | done with a limit (2026-12-20): counting accuracy measured against a hand count (by Claude; a person should recount one window). Offline model finds 71 % of the vehicles, the live model 46 %: `edge/reports/flows/README.md` |
| G2 | edge → simulation | Camera data does not reach the simulated demand | The camera → twin link of the story is missing | Demir, Öykü | do (Phase 4, ADR 0008) | ADR 0006 forbids camera → control; nothing maps camera flows to SUMO demand | done: in `izmir_twin_v2` a camera count can also lower an overfilled entry. GEH < 5 in 36 % of the bins, target 85 % **not met**: `simulation/validation/REPORT_v2.md` "Camera scenario" |
| G3 | simulation | The network is an AI-side placeholder (`osm_corridor_v1`): synthesized equal-split plans, uncalibrated background demand; `lane_map` naming oddities (1-lane link as `north_east_1`, Talatpaşa as `north_east_2_*`); Talatpaşa median lane may turn left into Ziya Gökalp in SUMO | Every result is "relative, placeholder" | Öykü (authorised: Demir) | do (Phase 1: twin in `simulation/`) | `ai/sim_fixtures/osm_alsancak_v1/README.md` ASSUMPTIONS; `edge/configs/roi/README.md`; no `turn:lanes` in OSM at any light | done (2026-12-18): `izmir_twin_v1` replaces it as main fixture; lane_map renamed; Talatpaşa → Ziya Gökalp left turn removed by patch |
| G4 | ai | Emergency corridor below target: ≤ 38 % vs ≥ 50 % | KPI not met | Demir | do: evidence-based attempt (Phase 5), report honestly | `ai/reports/results_v0.3/REPORT.md` Table 1, §5 | open |
| G5 | ai | KPIs not in proposal units (min, g/km, min over 3 km) and not against the targets in one place | The audience cannot compare with the proposal | Demir | do (Phase 5) | v0.3 converts targets to relative changes ("absolute minutes not comparable on placeholder networks") | open |
| G6 | ai, integration | Demo runs Webster by default; trained policy not loaded; controller cannot be switched at runtime | "MARL usable from the UI" not possible | Demir | do (Phase 6) | `docker-compose.yml`: `BRIDGE_POLICY=webster`, `AI_WITH_TORCH=false`; `bridge/__main__.py` has no control topic | done: DQN is the demo default, controller switch at runtime at a phase boundary (ADR 0009; a6fed1e, 2eb03c3, e2e `test_control.py`) |
| G7 | ai, backend, dashboard | Green wave only via a Docker signal (`kill -s SIGUSR1 ai-bridge`), no UI button | "Green wave usable from the UI" not possible | Demir, Ario | do (Phase 6) | `docs/runbook.md` "What to show" | done: "Send ambulance" in the control bar → signed V2I request → green wave, ETA shown (452bb9f, e2e) |
| G8 | dashboard | No results, story or before/after view for non-experts | The talk needs slides instead of the product | Ario (authorised: Demir) | do (Phase 7) | `dashboard/README.md`: operator view only | done: Overview, Before/after replay, Green wave time–space, Camera → twin, Results tabs (452bb9f), EN/TR, light/dark |
| G9 | integration | No one-command, preflighted demo; port conflicts; synthetic camera outages during talks | Risky live demo | Demir | do (Phase 8) | runbook has 2 commands + manual `.env`; `fake-camera` outage every 120 s | done: `make demo` with preflight, configurable ports, no outages in presentation mode (c7e8b02, b525c16); fresh-clone timing in PROGRESS |
| G10 | all | No presentation pack (figures, video, demo script, summary) | Manual slide work | Demir | do (Phase 9) | no `presentation/` folder | done: `make presentation` (17 figures, byte-identical rebuild, GIFs local), summary, Turkish demo script, slide outline, 24 screenshots via `scripts/screenshots.py` (local, not committed) |
| G11 | edge | No ambulance / fire-truck detection (COCO weights); taxis read as light commercial; motorcycles missed; TensorRT/Jetson untested | Emergency vehicles cannot be seen by cameras | Nihat (authorised: Demir) | do (Phase 2b); TensorRT measurement only if NVIDIA hardware is reachable | `edge/configs/class_map.yaml`: ambulance/fire_truck `null`; live_vision.md daytime: 7 bus, 1 motorcycle in 551 pictures | open |
| G12 | simulation | No real SUMO twin: OSM network, O/D from IZUM, scenarios (rush hour, accident, emergency), calibration/validation, signal plans | Core deliverable of the proposal missing | Öykü (authorised: Demir) | do (Phase 1) | `simulation/` holds only a README and empty folders | done with a gap (2026-12-19): `izmir_twin_v2` asks for 100 % of the peak counts and does not lock up. Off-peak counts met; morning GEH (38 %) and one speed **not met**; no evening count exists: `simulation/validation/REPORT_v2.md` |
| G13 | analysis | Queueing models, Webster from field values, CAPEX/OPEX | Missing analysis slides | Ayça | slot: "in progress: Ayça" | `analysis/` holds a README and empty folders; Webster saturation flow is an ASSUMPTION (1800 veh/h/lane) | open |
| G14 | hardware | ESP32 board, interlock, watchdog, LoRa/BLE hardware | Fail-safe KPI (< 35 ms) not measurable | Tolga | slot: "in progress: Tolga" (simulators exist in `integration/testbench`) | `hardware/` holds a README and empty folders | open |
| G15 | edge | Fleet ramp test done live on 2026-12-16 (levels 1–3 clean, recommended budget **2**); no reviewed fleet run yet; pilot analysis based on one probe round | Fleet numbers are a proposal, not measured | Nihat, Demir | partial: ramp report committed, budget set to 2 in `edge/configs/live.yaml`; the fleet stays **off** in this task | `edge/reports/probe/ramp_2026-12-16.md`; commits `c06b989`, `881f3f4`, `ab8750b` | partial: ramp report committed, fleet budget 2 in `edge/configs/live.yaml`; fleet stayed **off** in this task. 2026-12-18 the single-stream recorder tripped the server guard after a session rotation (reconnect closed, then timeout): evidence that even one connection sees server-side refusals; recommend the fleet stay off until Nihat reviews `data/raw/edge_telemetry/drops.jsonl` |
| G16 | mobile | The mobile app has no owner | Not shown | TBD | out of scope, noted | README "Team and ownership" | out of scope |
| G17 | ai | 15-min forecast not rerun on v1 / the twin | Forecast is toy-only | Demir | do if < 30 min compute (Phase 5) | `ai/README.md` "Limits" | not done (decision 2026-12-18): the generator is built for the toy corridor's O/D table; the twin would need a new multi-day generator plus 28 simulated 24-h days, well above the 30-min rule. Forecast stays toy-only, stated in the results report |
| G18 | integration, backend, ai | Known small issues from PR #37: fake snapshot cameras report stream fps (12.0); `test_dashboard_is_served` hard-codes port 3000; black 25 vs 26 parse `ai/src/corridor_ai/reporting/v1b.py` differently | Wrong fps label; e2e cannot run on other ports; CI format flakiness | Demir (Ario: fake_camera) | do (Phase 8) | `backend/simulator/fake_camera.py:105` `"fps": 12.0`; `integration/e2e/test_stack.py:51` | done: fps = 3 / interval for snapshot cameras (ca6658a), e2e dashboard URL configurable (b525c16), v1b.py parses the same under black 25 and 26 (ca6658a) |
| G19 | ai | **New.** `eclipse-sumo==1.28.0` pulls `sumo-data` 1.29: libsumo fails to load in a fresh venv and in the bridge image (all 46 SUMO tests failed) | A fresh clone or a rebuilt image cannot run SUMO | Demir | do: pinned `sumo-data==1.28.0` (commit `92a305d`) | baseline `_local/logs/baseline_ai_sumo.log` | done (Phase 0) |
| G20 | backend | **New.** Compose default `CAMERA_MAX_TRACKED=50` disagreed with ADR 0007, config and docs (150) | Fleet cameras beyond 50 rejected under compose | Ario (authorised: Demir) | do (commit `fa89b7e`, from the wip branch) | `backend/docker-compose.yml` | done (Phase 0) |
| G21 | edge | **New.** Fleet: persistent-stream drops did not pause the snapshot workers; reference checks could compare against an old picture | A server drop could be followed by more connections at once | Nihat (authorised: Demir) | do (commit `881f3f4`, from the wip branch, with tests) | `edge/src/corridor_edge/fleet/runner.py` | done (Phase 0) |
| G22 | machine | **New.** The Mac ran on battery at the start of the task (58 %) | Long jobs can stop when the lid closes | Demir | noted; every long job runs under `caffeinate -i` | `pmset -g batt` 2026-12-18 00:55 | noted |
| G23 | simulation | **New (2026-12-19).** The twin carries 25 % of the observed peak counts; at 100 % it locks up (AM: 1,025–2,007 teleports, 3,498–26,387 vehicles never entered) | The replay shows free flow; v1.0 results do not describe a jammed Alsancak | Öykü (authorised: Demir) | do (congestion study, Phase 1) | `docs/congestion/problem_statement.md` §5 | done: no deadlock in 40 validation runs at 100 % demand, at most 0.74 % teleports (ADR 0010) |
| G24 | simulation | **New.** Arterial merges use strict priority (33 merges): the side road starves | Artificial gridlock | Öykü (authorised: Demir) | do (Phase 1) | isolated merge test: 39 against 3,597 veh/h; zipper 2,652 each | done: zipper merges, F01 and F16 in `simulation/network/izmir_twin_v2/FIXES.md` |
| G25 | simulation | **New.** 46 arterial crossings have no signal in the twin, some with OSM signal nodes within 25 m | Artificial gridlock | Öykü (authorised: Demir) | do (Phase 1) | e.g. Gazi × Halit Ziya, Fevzi Paşa × Gaziler | done: 16 crossings signalised (F02; 9 of them ASSUMPTION), four nodes joined (F03) |
| G26 | ai | **New.** No max-pressure, actuated, coordinated, spillback-aware or gating strategy; no congestion KPIs (total delay with departDelay, MFD, LOS, spillback) | The best solution cannot be named | Demir | do (Phases 2–3) | `ai/src/corridor_ai/control/` | implementation done: `ai/src/corridor_ai/congestion/`; the comparison is in results v2.0 |
| G27 | dashboard | **New.** Simulated `inference_ms` is charted as edge latency; `public/kpi.json` is static; congestion analytics uses a static BPR curve and a demo graph | Values look measured and are not | Ario (authorised: Demir) | do (Phase 5) | `dashboard/` Live tab | done: every number on the Congestion and System performance tabs comes from the running stack or names its benchmark; `kpi.json` and the simulated inference time are gone (ADR 0011) |
| G28 | edge | **New.** The fine-tuned detector is worse on cars (AP50 0.50 against 0.59) | Counting would degrade if it were used | Nihat (authorised: Demir) | do (Phase 6) | `edge/reports/detection/REPORT.md` | done: one model per class; cars come from the stock model (AP50 0.60 again), the fine-tuned one only adds ambulances (0.85): `edge/reports/detection/REPORT.md` |

## Phase 0 baseline (2026-12-18, before any change of this task)

| Suite | Result |
|---|---|
| `ai` unit (`-m "not sumo"`) | 210 passed |
| `ai` SUMO (`-m sumo`) | 46 failed in a fresh venv (G19); 46 passed after pinning `sumo-data` |
| `edge` | 205 passed, 2 skipped (with the wip fix) |
| `backend` | 200 passed |
| `integration` unit | 43 passed |
| `dashboard` lint, typecheck, vitest, build | pass (97 tests) |
| contracts `validate_contracts.py` | pass |

Checkpoints found (v1, control mode `six`, copied to the gitignored `ai/checkpoints/`):

| Policy | Held-out waiting at demand 1.0 (v0.3) | sha256 |
|---|---|---|
| `dqn/osm_corridor_v1/v1six_dqn_seed1` (best DQN) | 27.85 ± 0.66 s | `c233a9da05a655a2b36c72cdd8af5a1c6adf88076d8b4da3cd505b45aef6b213` |
| `ppo_ippo/osm_corridor_v1/v1six_ppo_seed1` (best IPPO) | 29.07 ± 0.58 s | `fb8eb903442a1e3835b7a3cc3d8640d5ac130bf10b53883c15462006bcf8fdff` |
| other seeds (DQN 0, 2; IPPO 0, 2) | 28.01 / 28.87 / 29.12 / 29.36 s | listed in `PROGRESS.md` |

Team data files: all four found in `../data/` and copied to the gitignored `data/raw/`
(`izbb-izum-anaarter-arac-sayim-guncel.xlsx`, `izbb-hiz-sure-verileri.xlsx`,
`eshot-otobus-hatlari.csv`, `eshot-otobus-hareketsaatleri.csv`).

Machine: Docker 29.2.1 running; ports 3000, 8000, 1883, 9001, 8090 free; on battery (G22).
