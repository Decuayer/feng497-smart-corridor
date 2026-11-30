# Changelog

All notable changes to this repository. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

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
