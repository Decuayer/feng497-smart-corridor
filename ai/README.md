# ai/: MARL signal control, emergency green corridor, forecasting and LLM decision support

- **Owner:** Demir Cücü (CE)
- **Status:** in progress. TASK-301a done (signal-control layer, environment, baselines, PPO smoke training); TASK-301b MUST items done (full IPPO and DQN training, multi-scale evaluation, paired tests; NICE items open); TASK-302 **partially met** (emergency green corridor; rerun on `osm_corridor_v1` with the v1 policies: ≤ 38 %, no induced gridlock; #4 still open, #5 measured; see results). TASK-303 done (forecasting criterion met; LLM briefings accepted with a local qwen3:4b-instruct; incident-aware forecast alerts open).

## Purpose

| Task | Scope | Status |
|---|---|---|
| TASK-301 | Multi-agent RL signal control (PPO / DQN, PyTorch), one agent per intersection, action masking under the signal safety limits; fixed-time and Webster baselines; TensorBoard | 301a done; 301b MUST done (NICE: MAPPO ablation, reward sweep open) |
| TASK-302 | Proactive emergency green corridor: pre-clear the current and next two intersections, then hand control back to MARL safely | partially met; MUST follow-ups [#4](https://github.com/Decuayer/feng497-smart-corridor/issues/4), [#5](https://github.com/Decuayer/feng497-smart-corridor/issues/5) |
| TASK-303 | 15-min density forecasting (rolling-origin backtests) and an LLM decision-support agent with grounded briefings and incident summaries | done on placeholder/synthetic data (forecast criterion met; LLM accepted with qwen3:4b-instruct) |

The original task list (Turkish) is in [`docs/tasks_tr.md`](docs/tasks_tr.md).

**Documentation for the course report:**
- [`docs/signal_control.md`](docs/signal_control.md): phase machine, safety monitor, fixed-time and Webster baselines, `signal_command` output.
- [`docs/mdp_formulation.md`](docs/mdp_formulation.md): state, action and mask, reward, IPPO-PS, training protocol.
- [`docs/forecasting.md`](docs/forecasting.md): data (simulated detectors, IZUM calibration), models, rolling-origin backtest, results.
- [`docs/llm_agent.md`](docs/llm_agent.md): synthetic logs, fact sheet, prompt, grounding validator, providers, acceptance.
- [`docs/emergency_corridor.md`](docs/emergency_corridor.md): route look-ahead, ETA, queue-flush lead time, arbitration, release and recovery, acceptance method.

## Scope

**Belongs here:** RL environments, agents and training; controller logic and arbitration; emergency preemption; forecasting; LLM decision support; the thin SUMO adapter the controllers need; small *placeholder* SUMO fixtures.

**Does not belong here:** the real SUMO network, O/D matrices and scenarios (`simulation/`, Öykü); MQTT, REST/WebSocket and the log store (`backend/`, Ario); firmware and V2I authentication (`hardware/`, Tolga); camera inference (`edge/`, Nihat); analytical queueing / Webster / CO₂ models (`analysis/`, Ayça).

## Layout

```
ai/
├── pyproject.toml · requirements.txt · requirements-dev.txt
├── configs/       base.yaml (safety limits, sim, env, reward) · fixtures.yaml · marl_ppo.yaml · baselines.yaml
├── docs/          signal_control.md · mdp_formulation.md · tasks_tr.md
├── src/corridor_ai/
│   ├── common/    config (typed, limits enforced) · paths · registry (contracts + fixtures) · contracts · seeding
│   ├── sim/       tls_model · phase_machine · safety_monitor · session (libsumo/TraCI) · demand · metrics · core
│   ├── control/   base · fixed_time · webster · command_sink (signal_command JSONL)
│   ├── marl/      env (PettingZoo ParallelEnv) · observations · actions · reward · networks · agents/ppo · train · evaluate
│   ├── emergency/ intake · network (movements) · preemption (look-ahead, ETA, arbitration) · scenario · recovery · evaluate
│   └── bridge/    live connection to the backend (MQTT), see Live bridge
├── scripts/       make_toy_corridor.py · build_osm_corridor.py
├── sim_fixtures/  toy_corridor/ (6 junctions, 3.0 km) · osm_alsancak_v0/ (OSM wizard, 29 lights, corridor.yaml)   ← PLACEHOLDERS
├── tests/         unit/ (no SUMO; CI) · integration/ (@pytest.mark.sumo)
├── prototype/     legacy MAPPO prototype (kept for reference, see Known issues)
├── runs/          gitignored: TensorBoard, evaluation outputs, route cache
└── checkpoints/   gitignored: model weights
```

## Interfaces

| Direction | Contract |
|---|---|
| Consumes | [`intersections.yaml`](../shared/contracts/intersections.yaml) (agent ids), later [`queue_telemetry`](../shared/contracts/schemas/queue_telemetry.schema.json), [`emergency_request`](../shared/contracts/schemas/emergency_request.schema.json), [`system_log_event`](../shared/contracts/schemas/system_log_event.schema.json), SUMO network + scenarios (configurable path in `configs/fixtures.yaml`) |
| Produces | [`signal_command`](../shared/contracts/schemas/signal_command.schema.json) (schema-validated JSONL via `control/command_sink.py`, incl. `mode: preemption` / `recovery`; live over MQTT: `bridge/`), [`system_log_event`](../shared/contracts/schemas/system_log_event.schema.json) (emergency events, `synthetic: true`), [`emergency_request`](../shared/contracts/schemas/emergency_request.schema.json) (for simulated EVs) |

## Setup

From the repository root. Tested with **Python 3.14.4** and **SUMO 1.28.0** (pip `eclipse-sumo`) on macOS. **ASSUMPTION:** Python ≥ 3.12, because the pinned numpy/pandas/scipy versions require it.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r ai/requirements-dev.txt && pip install -e ai --no-deps
export SUMO_HOME="$(python -c 'import sumo; print(sumo.SUMO_HOME)')"
pre-commit install                      # ruff, black, size check, contracts, ai unit tests
```

Optional, for the LLM briefings (TASK-303): install [Ollama](https://ollama.com), then run `ollama pull qwen3:4b-instruct` (2.5 GB). Without a model, the `template` provider works, and the pipeline falls back to it.

## Live bridge

`python -m corridor_ai.bridge` connects the AI to the backend over MQTT ([v0.2 contracts](../shared/contracts/mqtt_topics.md)). SUMO (`izmir_twin_v2`) stands in for the streets.

```bash
python scripts/init_env.py                                            # once
cd backend && docker compose --env-file ../.env up -d --build && cd ..
python -m corridor_ai.bridge --env-file .env                          # adaptive Webster
python -m corridor_ai.bridge --env-file .env --controller max_pressure --shadow   # B0 runs next to it
```

| Part | What it does |
|---|---|
| `runner.py` | One simulated second per real second (`--speed`): controller, safety (PhaseMachine), messages |
| `commands.py` | A `signal_command` per phase change; an adaptive green is extended in steps of 10 s, up to 60 s |
| `world.py` | Virtual cameras and transponders, on the `edge` and `v2i` accounts. Emergencies take the real path: signed frame → backend → verified request → preemption |
| `policy.py` | IPPO / DQN checkpoint. It must match the fixture's lights and `--control-mode` |
| `link.py` | Connections, heartbeat, last will, link monitor |
| `briefing.py` | Separate service, see below |

**Ambulance on demand.** `kill -USR1 <pid>` (Docker: `docker compose kill -s SIGUSR1 ai-bridge`) sends an extra ambulance over the corridor. A verified request from a transponder outside SUMO, e.g. real hardware or [`fake_v2i`](../integration/README.md), also adds a vehicle. It drives the KPI route at SUMO's speed, so it can be ahead of or behind the position that the transponder reports.

**Operator briefing.** `python -m corridor_ai.bridge.briefing --env-file .env --interval 300` reads the logs of all modules, builds a fact sheet of the last 30 min and publishes a briefing (`ai/briefing`) for the dashboard. The provider comes from `configs/llm.yaml` / `LLM_PROVIDER`; `--provider template` needs no model. Only text that passes the grounding check is published.

**Fallback.** If the broker or the backend is gone for 2 s, or the policy gives an illegal action or fails, every controlled light runs a local adaptive Webster plan (flows of the last 5 min). Without the link no command is sent and no emergency green is held; log events are kept and sent later.

**Runtime control (ADR 0009).** `ai/control` (from the backend only) switches the controller at the next phase boundary, the scenario, the speed, dispatches an ambulance or fire truck, or resets; the state is in `ai/status` → `runtime`. A missing checkpoint falls back to Webster.

**Live control and shadow baseline (ADR 0011).** The same command topic also sets the demand, blocks a lane, adds the spillback guard or gating, and starts a second simulation with today's plans (B0) on the same seed. `live_metrics.py` publishes the congestion numbers of the running simulation (`ai/metrics`): MFD point, level of service, spillback, route times, measured step and decision times.

**Live twin (ADR 0008).** In scenario `live_camera`, `bridge/live_demand.py` reads the backend's stored 5-min bins of `tekel-meydani` over REST (viewer login `LIVE_TWIN_API_LOGIN`) and inserts extra simulated vehicles on the camera's two edges, so that profile + extra = the latest bin. No recent bin → IZUM profile and one log event. It only calls `route.add`/`vehicle.add`; the tests check that it cannot reach a controller.

**Time.** `timestamp` is real UTC, simulation time is in `sim_time_s`, and every message is marked `synthetic`.

## Experiments (one line each)

**Demo (presentation, ~20 s):** `python -m corridor_ai.demo` runs signal control (incl. Webster at the best swept saturation flow), the emergency corridor, the 15-min forecast with the incident-aware alerts, and an LLM briefing with forecast alerts on one seed and writes a short `ai/runs/demo/<timestamp>/demo.md`. All results are labelled as placeholder-fixture results. Options: `--provider template` (no local model), `--dqn none`, `--forecast quick|skip`.

**Real-network onboarding (when Öykü's network arrives):** `python -m corridor_ai.onboarding --name real_v1 --net <net.xml.gz> --tls alsancak_station=<id> … [--routes <rou.xml>] [--write]`. It checks the six lights (they exist, no conflicting greens, every lane gets green), finds the corridor route and its length, writes the fixture entry, runs fixed-time and random-action smoke runs (0 drift / 0 violations), and reports whether the trained checkpoints fit. Report: `ai/runs/onboarding/<name>/report.md` (PASS/WARN/FAIL plus next commands). Tested on the OSM placeholder as a stand-in (6 s).

All commands run from the repository root. Outputs go to `ai/runs/` (TensorBoard, CSV) and `ai/checkpoints/` (weights). Neither is committed.

| Experiment | Command |
|---|---|
| Unit tests (no SUMO) | `cd ai && python -m pytest tests -m "not sumo"` |
| SUMO integration tests incl. drift regression (~30 s) | `cd ai && python -m pytest tests -m sumo` |
| 301a PPO smoke training (20 episodes, ~50 s) | `python -m corridor_ai.marl.train --config ai/configs/marl_ppo.yaml --fixture toy_corridor --seed 0 --episodes 20 --run-name 301a_smoke_seed0` |
| TensorBoard | `tensorboard --logdir ai/runs` (301b: `ppo_ippo/<fixture>/301b_ippo_seed{0,1,2}`, `dqn/<fixture>/301b_dqn_seed0`) |
| 301a baseline comparison (~1 min) | `python -m corridor_ai.marl.evaluate --config ai/configs/marl_ppo.yaml --fixture toy_corridor --controllers fixed_time webster ppo actuated --checkpoint ai/checkpoints/ppo_ippo/toy_corridor/301a_smoke_seed0/model_final.pt --seeds 1000 1001 1002 1003 1004 1005 1006 1007 1008 1009 --scales 1.0 --out ai/runs/eval/toy_corridor/301a_smoke` |
| 302 OSM-corridor PPO smoke policy (40 episodes, ~4 min) | `python -m corridor_ai.marl.train --config ai/configs/marl_ppo.yaml --fixture osm_corridor --seed 0 --episodes 40 --run-name 302_osm_smoke_seed0` |
| 302 acceptance, toy corridor (~10 min) | `python -m corridor_ai.emergency.evaluate --config ai/configs/emergency.yaml --fixture toy_corridor --controllers fixed_time ppo --checkpoint ai/checkpoints/ppo_ippo/toy_corridor/301a_smoke_seed0/model_final.pt --seeds 1000 1001 1002 1003 1004 1005 1006 1007 1008 1009 --scales 1.0 1.5 --name 302_acceptance` |
| 302 acceptance, OSM corridor (~10 min) | `python -m corridor_ai.emergency.evaluate --config ai/configs/emergency.yaml --fixture osm_corridor --controllers fixed_time ppo --checkpoint ai/checkpoints/ppo_ippo/osm_corridor/302_osm_smoke_seed0/model_final.pt --seeds 1000 1001 1002 1003 1004 1005 1006 1007 1008 1009 --scales 1.0 --name 302_acceptance` |
| 301b IPPO training (per fixture and seed 0/1/2, 300 episodes; toy ~25 min, OSM ~60 min, 8 jobs in parallel) | `python -m corridor_ai.marl.train --config ai/configs/marl_ppo.yaml --fixture toy_corridor --seed 0 --episodes 300 --run-name 301b_ippo_seed0` |
| 301b DQN training (per fixture, seed 0, 150 episodes) | `python -m corridor_ai.marl.train --config ai/configs/marl_dqn.yaml --fixture toy_corridor --seed 0 --episodes 150 --run-name 301b_dqn_seed0` |
| 301b evaluation, 180 runs per fixture (toy ~3 h; OSM estimated at 3 h or more serially, so it was run as 12 parallel shards by scale and seed group in ~2 h 40 min with identical results, since seeds are deterministic) | `python -m corridor_ai.marl.evaluate --config ai/configs/marl_ppo.yaml --fixture toy_corridor --controllers fixed_time webster --policy ippo_s0=ai/checkpoints/ppo_ippo/toy_corridor/301b_ippo_seed0/model_final.pt ippo_s1=ai/checkpoints/ppo_ippo/toy_corridor/301b_ippo_seed1/model_final.pt ippo_s2=ai/checkpoints/ppo_ippo/toy_corridor/301b_ippo_seed2/model_final.pt dqn_s0=ai/checkpoints/dqn/toy_corridor/301b_dqn_seed0/model_final.pt --group ippo_mean=ippo_s0,ippo_s1,ippo_s2 --seeds 1000 1001 1002 1003 1004 1005 1006 1007 1008 1009 --scales 0.7 1.0 1.5 --out ai/runs/eval/toy_corridor/301b_final` |
| 302 rerun with the 301b policies (one shard; the full matrix is split by fixture, scale and seed group, 18 shards in ~10 min) | `python -m corridor_ai.emergency.evaluate --config ai/configs/emergency.yaml --fixture toy_corridor --controllers fixed_time --policy ippo_s0=ai/checkpoints/ppo_ippo/toy_corridor/301b_ippo_seed0/model_final.pt ippo_s1=ai/checkpoints/ppo_ippo/toy_corridor/301b_ippo_seed1/model_final.pt ippo_s2=ai/checkpoints/ppo_ippo/toy_corridor/301b_ippo_seed2/model_final.pt dqn_s0=ai/checkpoints/dqn/toy_corridor/301b_dqn_seed0/model_final.pt --group ippo=ippo_s0,ippo_s1,ippo_s2 --seeds 1000 1001 1002 1003 1004 --scales 1.0 --name 302r_noyield/shards/s1.0_g1` |
| 302 rerun, drivers-yield variant | same command with `--config ai/configs/emergency.yaml ai/configs/emergency_yield.yaml` and `--name 302r_yield/...` |
| Merge shards into one summary | `python -m corridor_ai.emergency.evaluate --config ai/configs/emergency.yaml --fixture toy_corridor --merge ai/runs/emergency/toy_corridor/302r_noyield/shards/* --name 302r_noyield/final` |
| Spillback guard (experimental, off by default) | add `--set emergency.spillback_guard=true` |
| 303 simulated detector days (28 days, IZUM-calibrated; ~70 s with 10 jobs) | `IZUM_COUNTS_PATH=<xlsx> python -m corridor_ai.forecasting.scenario --name toy_28d --jobs 10` |
| 303 rolling-origin backtest + IZUM day-ahead check (~25 s) | `IZUM_COUNTS_PATH=<xlsx> python -m corridor_ai.forecasting.backtest --data ai/runs/forecasting/toy_28d --izum` |
| 303 synthetic system logs (20 SUMO scenarios, ~7 s with 10 jobs) | `python -m corridor_ai.decision_support.synthetic_logs --name synthetic_v1 --jobs 10` |
| 303 LLM acceptance, template provider (no model) | `python -m corridor_ai.decision_support.evaluate --logs synthetic_v1 --provider template` |
| 303 LLM acceptance, local Ollama model | `LLM_MODEL=<model> python -m corridor_ai.decision_support.evaluate --logs synthetic_v1 --provider ollama` |
| 302 on `osm_corridor_v1`, Webster base, green wave on all 11 lights of the route (one shard; the full matrix of 4 base controllers × 2 demands × yield/no-yield × 6/11 lights × 10 seeds took ~1 h with 12 jobs) | `python -m corridor_ai.emergency.evaluate --config ai/configs/emergency.yaml --fixture osm_corridor_v1 --controllers webster --seeds 1000 --scales 1.0 --name v1b_302_noyield_corridor/shards/s1.0_1000_webster --set emergency.preempt_lights=corridor` |
| Calibrated morning peak (one seed; `osm_corridor_v1_am_peak_stress` likewise) | `python -m corridor_ai.marl.evaluate --config ai/configs/marl_ppo.yaml --fixture osm_corridor_v1_am_peak --horizon 3600 --controllers fixed_time webster --seeds 1000 --scales 1.0 --out ai/runs/eval/osm_corridor_v1_am_peak/one_seed` |
| Results report v0.3 (reads `ai/runs/` only; ~2 min incl. the full test suite, ~10 s with `--skip-tests --skip-history`) | `python -m corridor_ai.reporting.build_report` → `ai/reports/results_v0.3/` |
| Re-measure the legacy prototype's phase drift (~3 s) | `python -m corridor_ai.reporting.prototype_drift` |
| Rebuild the toy fixture / OSM corridor routes | `python ai/scripts/make_toy_corridor.py` · `python ai/scripts/build_osm_corridor.py` |

Any config value can be overridden with `--set key=value`, e.g. `--set env.reward.beta=0.2 limits.all_red_mode=conflicting_only`.

## Results

> **Current: [`reports/results_v3.0/REPORT.md`](reports/results_v3.0/REPORT.md)**: morning and corrected evening peak, 972 runs on fresh seeds. Plan: [`evaluation_plan_v3.md`](../docs/delivery/evaluation_plan_v3.md). Rebuild: `python -m corridor_ai.reporting.results_v3_0 --runs RUNS_DIR --out ai/reports/results_v3.0`.
>
> **Overload, street works and scorecard: [`reports/results_v2.0/REPORT.md`](reports/results_v2.0/REPORT.md)** on the congested twin `izmir_twin_v2` (1,872 registered runs on 12 held-out seeds, scorecard, robustness, what gets worse). Rebuild: `python -m corridor_ai.congestion.final`, then `python -m corridor_ai.reporting.results_v2_0` and `python -m corridor_ai.reporting.recommendation`.
>
> Before that: [`reports/results_v1.0/REPORT.md`](reports/results_v1.0/REPORT.md) on the digital twin `izmir_twin_v1` (plain-language summary, scorecard against the proposal, 400 held-out runs, green-wave variants and the empty-corridor ceiling). Rebuild: `python -m corridor_ai.reporting.eval_v1_0 all`, `greenwave_v1_0 select|heldout|ceiling`, then `results_v1_0`. The sections below are the history on older networks.
>
> The consolidated results report for the supervisor, with the scorecard, every experiment family, figures, per-seed tables and the inconsistencies found between the PRs and the raw data, is [`reports/results_v0.3/REPORT.md`](reports/results_v0.3/REPORT.md). v0.3 adds the emergency corridor and the calibrated morning peaks on `osm_corridor_v1`; [v0.2](reports/results_v0.2/REPORT.md) and [v0.1](reports/results_v0.1/REPORT.md) are kept for comparison. Where it differs from this README, the report follows the raw data.

### 301 on osm_corridor_v1: main result (2026-12-11)

> **Fixture: osm_corridor_v1. Relative improvement on a placeholder fixture, not the real digital twin.**

IPPO (3 seeds × 300 episodes of 1 h) and DQN (3 seeds × 150 episodes of 30 min), trained from scratch on the rebuilt OSM network, control mode `six`. Evaluation: 10 held-out seeds (1000–1009), 1 h after a 300 s warm-up. IPPO and DQN are the per-seed mean of their 3 policies. Values are mean ± 95 % CI.

| Demand | Controller | Waiting (s) | vs fixed-time | vs Webster | Travel time (s) | vs fixed-time | vs Webster |
|---|---|---|---|---|---|---|---|
| 0.7 | fixed-time | 40.5 ± 0.9 | – | – | 213.8 ± 1.8 | – | – |
| 0.7 | Webster | 27.8 ± 0.7 | −31.3 % | – | 200.5 ± 1.7 | −6.2 % | – |
| 0.7 | IPPO | 25.5 ± 0.6 | −37.0 % | −8.3 % | 197.5 ± 1.5 | −7.6 % | −1.5 % |
| 0.7 | **DQN** | **24.8 ± 0.5** | −38.8 % | −10.8 % | **196.4 ± 1.4** | −8.2 % | −2.1 % |
| 1.0 | fixed-time | 46.2 ± 1.4 | – | – | 222.9 ± 2.5 | – | – |
| 1.0 | Webster | 33.9 ± 1.5 | −26.6 % | – | 209.9 ± 2.6 | −5.8 % | – |
| 1.0 | IPPO | 29.2 ± 0.6 | −36.8 % | −13.9 % | 203.8 ± 1.7 | −8.6 % | −2.9 % |
| 1.0 | **DQN** | **28.2 ± 0.6** | −38.8 % | −16.7 % | **202.3 ± 1.6** | −9.2 % | −3.6 % |
| 1.5 | fixed-time | 85.4 ± 7.6 | – | – | 275.8 ± 8.2 | – | – |
| 1.5 | Webster | 93.5 ± 8.6 | +9.5 % | – | 284.3 ± 10.5 | +3.1 % | – |
| 1.5 | IPPO | 47.1 ± 1.5 | −44.8 % | −49.6 % | 231.3 ± 2.7 | −16.2 % | −18.6 % |
| 1.5 | **DQN** | **44.2 ± 1.2** | −48.2 % | −52.7 % | **226.4 ± 2.0** | −17.9 % | −20.4 % |

- Every difference in the table has p = 0.0020 (paired Wilcoxon, the smallest p possible with 10 seeds). IPPO and DQN win 10/10 seeds against both baselines at every demand, and so does each single training seed. 0 safety violations and 0 drift.
- **IPPO's 1-h problem does not appear on v1.** On the old `osm_corridor` it was worse than fixed-time over 1 h at demand 1.0 and 1.5 and stopped learning in 54 % of the high-demand training episodes; on v1 in 0 %. The settings were the same, only the network changed: v1 hardly jams. The algorithm was not improved, so the problem may return on a network that does.
- **DQN stays the main learned controller**: less waiting than IPPO on every seed (2.8–6.1 % less).
- **Limits.** v1's fixed-time plan is a synthesized equal split and Webster's saturation flow was not swept on v1. The forecast has not been rerun on v1.

### 301 and 302 on osm_corridor_v1: morning peaks and emergency corridor (2026-12-12)

> **Fixture: osm_corridor_v1 (and its calibrated morning peaks). Relative improvement on a placeholder fixture, not the real digital twin.**

Same v1 policies, 10 held-out seeds, 1 h. Full tables: report v0.3, sections 4.7, 4.8 and 5.5.

- **Morning peaks** (`am_peak` 07:30–08:30, `am_peak_stress` 08:30–09:30, IZUM-calibrated): the boundary entries saturate, about 1,700 / 2,350 vehicles cannot enter within the hour under every controller. Waiting vs fixed-time: DQN −6.3 % / −5.1 %, Webster −3.8 % / −5.4 %, IPPO +1.6 % / +0.8 %. In travel time IPPO is significantly worse than fixed-time (+2.0 % / +1.4 %), DQN significantly better (−2.0 % / −2.1 %). About 1 teleport per run: no gridlock.
- **IPPO's training stall does not return under heavy jams:** trained on `am_peak_stress` (3 seeds × 60 episodes), 0 of 180 episodes stalled (old network: 27–35 % of the first 60).
- **Emergency green corridor** (`emergency.evaluate`; new: Webster base and `--set emergency.preempt_lights=corridor`, which lets the green wave pre-clear all 11 lights of the route while the controllers keep their six). Median EV transit improvement, no-yield, demand 1.0 / 1.5:

  | Base controller | 6 pilot lights | all 11 lights |
  |---|---|---|
  | fixed-time | 16.6 % / 17.8 % | 34.0 % / 38.3 % |
  | Webster | 7.5 % / 13.2 % | 26.0 % / 31.5 % |
  | DQN | 5.2 % / 4.9 % | 22.6 % / 26.7 % |
  | IPPO | 6.5 % / 7.2 % | 22.6 % / 27.3 % |

  ≥ 50 % is reached in none of the 32 conditions (also with drivers yielding, where gains are lower). The 11-light wave beats the 6-light wave on every seed. Recovery ≤ 180 s: 57–98 % of releases. **0 preemption-induced gridlocks and 0 safety violations in 1,250 runs.** SUMO 1.28 crashed deterministically in 15 of the 320 yield pairs (sublane model); they are excluded and every comparison uses matched pairs only.

### 301a: PPO smoke run vs baselines

> **Fixture: toy_corridor. Relative improvement on a placeholder fixture, not the real digital twin.**

Setup: 1800 s horizon after a 300 s fixed-time warm-up; demand scale 1.0; 10 held-out seeds (1000–1009). PPO = IPPO-PS after **20 training episodes** (smoke run, seed 0), greedy. Mean ± 95 % CI; Δ relative to fixed-time.

| Controller | Travel time (s) | Waiting time (s) | Stops / veh | CO₂ (g/km) | Arrived | Safety violations |
|---|---|---|---|---|---|---|
| fixed-time | 268.9 ± 4.6 | 97.8 ± 2.1 | 3.26 ± 0.07 | 294.9 ± 1.9 | 1163 ± 15 | 0 |
| Webster | 176.1 ± 3.3 (−34.5 %) | 14.9 ± 0.8 (−84.8 %) | 1.67 ± 0.11 (−48.9 %) | 200.1 ± 2.5 (−32.1 %) | 1251 ± 18 | 0 |
| PPO (20 episodes) | 179.7 ± 2.3 (−33.2 %) | 17.4 ± 0.3 (−82.2 %) | 1.86 ± 0.03 (−43.1 %) | 204.6 ± 0.8 (−30.6 %) | 1247 ± 18 | 0 |
| actuated (reference, not safety-compliant) | 263.2 ± 4.3 (−2.1 %) | 92.4 ± 1.8 (−5.6 %) | 3.17 ± 0.05 | 290.3 ± 1.5 | 1160 ± 14 | 276 |

How to read this:
- The toy fixture's fixed-time plan is netconvert's untuned 42 s/42 s split, so it is a weak baseline. **Webster is the meaningful reference.**
- After only 20 episodes PPO is close to Webster but still behind it (waiting 17.4 vs 14.9 s). See 301b for the full training.
- Learning is visible on the fixed evaluation seed (TensorBoard `eval/*`): return −56.6 → −25.2 and waiting 24.0 → 17.3 s between episodes 5 and 20. Value loss fell 8.1 → 0.13.
- Every run of every safety-enforcing controller had **0 safety violations and 0 drift**.

### 301b: full IPPO and DQN training vs baselines (older networks)

> **Fixtures: toy_corridor and osm_corridor. Relative improvement on a placeholder fixture, not the real digital twin.**

Setup:
- **Training:** IPPO-PS, seeds 0/1/2 × 300 episodes; Double DQN, seed 0 × 150 episodes. Demand scale is randomised per episode in [0.8, 1.3].
- **Evaluation:** greedy policies; 1800 s horizon after a 300 s fixed-time warm-up; held-out seeds 1000–1009; demand scales 0.7, 1.0 and 1.5.
- **Reporting:** `ippo_mean` is the per-seed mean of the three IPPO seeds. Values are mean waiting time per vehicle (s) ± 95 % CI. p = paired Wilcoxon signed-rank over the 10 seeds (smallest possible p with n = 10 is 0.0020).
- **Safety:** 0 violations and 0 drift in all 360 evaluation runs and all training episodes.

Full tables (travel time, stops, CO₂, arrived; every single policy): `ai/runs/eval/<fixture>/301b_final/summary.md`.

**toy_corridor:** mean waiting time (s); Δ vs fixed-time and vs Webster.

| Scale | fixed-time | Webster | IPPO (mean of 3 seeds) | DQN | IPPO vs Webster (p) | DQN vs Webster (p) |
|---|---|---|---|---|---|---|
| 0.7 | 93.1 ± 2.5 | 13.5 ± 0.4 (−85.5 %) | 14.6 ± 0.3 (−84.3 %) | 13.4 ± 0.3 (−85.6 %) | +8.5 % (0.0020) | −0.3 % (0.92) |
| 1.0 | 97.8 ± 2.1 | 14.9 ± 0.8 (−84.8 %) | 16.2 ± 0.5 (−83.4 %) | 15.4 ± 0.4 (−84.3 %) | +8.8 % (0.0020) | +3.1 % (0.23) |
| 1.5 | 127.5 ± 8.9 | 24.9 ± 1.2 (−80.5 %) | 25.0 ± 1.8 (−80.4 %) | 23.4 ± 1.3 (−81.7 %) | +0.7 % (0.70) | **−6.1 % (0.0020)** |

All learned policies beat fixed-time at every scale (p = 0.0020). Fixed-time on the toy fixture is untuned (42/42 s), so **Webster is the benchmark**:
- IPPO is slightly but significantly **worse** than Webster at 0.7 and 1.0 (+8–9 % waiting), and equal at 1.5.
- At the assumed saturation flow (1800 veh/h/lane), DQN matches Webster at 0.7 and 1.0 and is significantly **better** at peak demand 1.5 (−6.1 % waiting). However, its travel time is +0.6 % (p = 0.08), so the gain is in waiting only. This peak advantage depends on the saturation flow (next point).
- **Saturation-flow sensitivity (s = 1500–1900 veh/h/lane).** On toy, DQN ties Webster at its best saturation flow at peak demand, and trails it by 10.5 % at normal demand. On OSM, DQN beats Webster by 12–21 % at every saturation flow.
  - *toy:* the peak result depends on s. Against the best-tuned Webster (s = 1900), DQN is +2.9 % (not significant), and at demand 1.0 it is +10.5 % (p = 0.037; best s = 1500).
  - *OSM:* DQN beats Webster at every s, and the best Webster by 12–21 % (p = 0.002).
  - Details: [`docs/signal_control.md`](docs/signal_control.md) §3.2. Command: `python -m corridor_ai.control.webster_sensitivity --jobs 10` (~3 min).

**osm_corridor:** mean waiting time (s); Δ vs fixed-time and vs Webster.

| Scale | fixed-time | Webster | IPPO (mean of 3 seeds) | DQN | IPPO vs fixed (p) | DQN vs fixed (p) | IPPO vs Webster (p) | DQN vs Webster (p) |
|---|---|---|---|---|---|---|---|---|
| 0.7 | 44.6 ± 2.3 | 41.2 ± 3.0 (−7.7 %) | 34.5 ± 2.4 (−22.8 %) | 34.5 ± 1.8 (−22.8 %) | **−22.8 % (0.0020)** | **−22.8 % (0.0020)** | **−16.3 % (0.0020)** | **−16.3 % (0.0020)** |
| 1.0 | 52.2 ± 2.2 | 58.0 ± 4.0 (+11.1 %) | 50.6 ± 3.6 (−3.0 %) | 44.1 ± 2.3 (−15.4 %) | −3.0 % (0.32) | **−15.4 % (0.0020)** | **−12.7 % (0.0020)** | **−23.9 % (0.0020)** |
| 1.5 † | 155.3 ± 27.6 | 181.1 ± 12.9 (+16.6 %) | 170.3 ± 11.5 (+9.7 %) | 170.2 ± 13.9 (+9.6 %) | +9.7 % (0.32) | +9.6 % (0.19) | −6.0 % (0.16) | −6.0 % (0.13) |

† **Scale 1.5 on OSM is an oversaturated stress test outside the training range.** Every controller leaves 600–1000 vehicles unfinished at the end of the horizon. The ranking there is not meaningful, and no learned-policy difference is significant.

How to read this:
- On the OSM placeholder, the learned policies beat both baselines significantly at 0.7. At 1.0 only **DQN** beats fixed-time significantly; IPPO is not significantly different from it. Both learned policies beat Webster at 1.0.
- Webster is worse than fixed-time on OSM at 1.0 and 1.5. Its splits come from measured flows under the assumed saturation flow (1800 veh/h/lane, ASSUMPTION), which is not calibrated for this network.
- The three IPPO seeds agree closely (toy waiting 16.1–16.3 s at 1.0), so the IPPO results are not a seed artefact.
- **Horizon caveat (found in the 302 rerun).** These results use the 1800 s training horizon. Over 3600 s on `osm_corridor` (seeds 1000–1009, demand 1.0, no EVs), all three IPPO policies are **worse than fixed-time**: waiting 107–127 s vs 83 s, and 291–368 vs 186 unfinished vehicles. DQN stays better (63 s, 141 unfinished). On toy, the IPPO baselines in the 1 h emergency runs did not gridlock. Training on longer episodes is a follow-up before the real-twin evaluation. Diagnostic results: `ai/runs/eval/osm_corridor/301b_horizon3600/`.

**Learning curves** (TensorBoard `eval/mean_waiting_time_s`, deterministic episode on seed 999):

| Run | Fixed-seed waiting: first eval → last 5 evals (s) | Status |
|---|---|---|
| toy IPPO seeds 0/1/2 | 24.0 → 14.8–17.8 | flattened after about 100 episodes; oscillates ± 1.5 s |
| toy DQN seed 0 | 16.4 → 14.9–15.8 | flattened from about episode 40 |
| osm IPPO seeds 0/1/2 | 51–63 → 43.3–47.9 | flattened after about 50–100 episodes; oscillates ± 2.5 s |
| osm DQN seed 0 | 48.1 → 42.1–51.4 | flattened, noisy |

Training-episode waiting (randomised demand) barely changed between episodes 200–250 and 250–300 (toy IPPO 17.1–17.5 → 16.6–17.4 s). More episodes with the current hyperparameters are unlikely to help. The open levers are the NICE items: reward weights, a MAPPO critic, and longer DQN training.

TensorBoard: `tensorboard --logdir ai/runs`, runs `ppo_ippo/<fixture>/301b_ippo_seed{0,1,2}` and `dqn/<fixture>/301b_dqn_seed0`.

### 302: emergency green corridor (acceptance)

**Status: PARTIALLY MET** (accepted as such).

- The ≥ 50 % EV transit-time target is met **only on the toy corridor at peak demand (scale 1.5) against fixed-time** (50.7 %). This is **not** a general outcome.
- **Against MARL** the improvement is bounded by a physical ceiling of about **26 % at scale 1.0**: EVs obey signals and other drivers do not yield, so a preempted EV still follows cars (empty-corridor EV time 178 s vs MARL baseline 241 s).
- **OSM placeholder results are not final.** With fixed-time base control, preemption gridlocked 2 of 10 seeds. The placeholder's fixed-time baseline is near saturation.
- Follow-ups:
  - [#4](https://github.com/Decuayer/feng497-smart-corridor/issues/4) (spillback guard): **deferred, open** until the real network and calibrated demand arrive. The guard helped on the debug seeds but not on the held-out seeds, so it ships off (see *302 rerun*);
  - [#5](https://github.com/Decuayer/feng497-smart-corridor/issues/5) (drivers yield): **measured and closed** in the *302 rerun*. ≥ 50 % against MARL is not reachable on the toy corridor in either variant.
- Safety acceptance met: 0 violations and 0 drift in all 240 runs (and in the 598 rerun runs).

> **Relative improvement on a placeholder fixture, not the real digital twin.**

Setup:
- 10 EVs per run on the KPI corridor route (the plan said 20; 10 leaves room to measure recovery between consecutive preemptions at the same intersection); EVs **obey signals** (no rescue lane) with speedFactor 1.3;
- horizon 3600 s; held-out seeds 1000–1009;
- baseline = same scenario, same seeds, same EV insertion times, **no preemption** (ASSUMPTION);
- improvement = 1 − median(preempt) / median(baseline);
- MARL = IPPO *smoke* policies (toy: 301a, 20 episodes; OSM: 40 episodes). The rerun with the 301b policies is below (*302 rerun*).

Full tables: `ai/runs/emergency/<fixture>/302_acceptance/summary.md`. Method: [`docs/emergency_corridor.md`](docs/emergency_corridor.md).

| Fixture | Base controller | Scale | EV transit median: base → preempt (s) | Improvement | ≥ 50 % | Recovery ≤ 180 s (of releases) | Non-EV travel Δ | Violations / drift |
|---|---|---|---|---|---|---|---|---|
| toy_corridor (3.0 km) | fixed-time | 1.0 | 447 → 229 | 48.8 % | no | 88 % | −24 % | 0 / 0 |
| toy_corridor | fixed-time | **1.5 (peak)** | 613 → 302 | **50.7 %** | **yes (only case)** | 72 % | −27 % | 0 / 0 |
| toy_corridor | MARL | 1.0 | 241 → 222 | 7.7 % | no | 97 % | −0.2 % | 0 / 0 |
| toy_corridor | MARL | 1.5 | 290 → 245 | 15.7 % | no | 80 % | −0.5 % | 0 / 0 |
| osm_corridor (3.18 km) | fixed-time | 1.0 | 451 → 396 | 12.2 % (mean −20.6 %), **not final** | no | 53 % | +11 % | 0 / 0 |
| osm_corridor | MARL | 1.0 | 436 → 370 | 15.1 %, **not final** | no | 72 % | +1.3 % | 0 / 0 |

How to read this:
- **Physical ceiling.** On an empty toy corridor a preempted EV needs 178 s. Without a rescue lane, an EV behind cars travels at about 50 km/h. Against the MARL baseline (241 s), even a perfect corridor could save at most about 26 % at scale 1.0. Preempted EVs already wait only about 9 s in total.
- **OSM, fixed-time.** Preemption **gridlocked 2 of 10 seeds** (1002, 1004). Without the 90 s hold budget it was 3 of 10. The mean therefore got worse. The placeholder scenario's fixed-time baseline is itself close to saturation. With MARL as the base controller there was no gridlock and the gain was consistent.
- **Recovery** counts releases (including hold timeouts) whose intersection queue stayed no worse than in the matched baseline within 180 s. The rest are mostly *censored*: the next EV's preemption at the same intersection came first (10 EVs/h).

### 302 rerun: 301b policies, spillback guard (#4), drivers-yield variant (#5)

> **Relative improvement on a placeholder fixture, not the real digital twin.**

**Status:** TASK-302 stays **PARTIALLY MET**.

**The ≥ 50 % target is defined against today's system (fixed-time control).**
- **Peak demand (1.5): met.** 50.7 %, and 53.0 % with drivers yielding.
- **Normal demand (1.0): borderline.** 48.6–48.8 %.
- **Against a learned controller: unreachable on this fixture.** Even a perfect corridor saves at most about 31 % against the MARL baseline (28 % with yielding), because the remaining EV time is mostly driving behind other cars.

**Issues**
- **#5 (drivers yield): measured, closed.** Yielding does not change whether ≥ 50 % against MARL is reachable.
- **#4 (spillback guard): deferred, open.** The guard removed the preemption-induced gridlocks on the 20 debug seeds, but not on the held-out seeds. It therefore **ships off by default** (`emergency.spillback_guard: false`) and stays available as an experimental option. #4 must be solved on the real network with calibrated demand before any real-network claim.

**Safety: met.** 0 violations and 0 drift in all 678 runs (598 in the matrix plus 80 guard-off runs).

**Main MARL controller: DQN** (for 302 and reporting). The 301b IPPO policies gridlock the OSM baselines over the 1 h horizon (see †).

**Setup**
- **Run:** same as 302: 10 EVs per run, 3600 s horizon, held-out seeds 1000–1009, matched no-preemption baseline.
- **Spillback guard:** **off**, the shipped default.
  - On toy the guard never triggered, so the toy rows are the same with it on or off.
  - The OSM rows were rerun with the guard off. The guard-on values are in the comparison below.
- **Base controllers:** fixed-time; DQN (301b, seed 0); IPPO (pooled over the three 301b training seeds; reference only). All policies act greedily.
- **Variants:**
  - *no-yield:* EVs obey signals, and nobody yields.
  - *yield:* `ai/configs/emergency_yield.yaml`, i.e. the SUMO `bluelight` device plus the sublane model, in both runs of each pair.

Full tables: `ai/runs/emergency/<fixture>/302r_{noyield,yield}/final/summary.md` (guard on, all controllers) and `ai/runs/emergency/osm_corridor/302r_{noyield,yield}_guard_off/final/summary.md`. They include per-policy rows, means, Wilcoxon tests and censored counts.

| Variant | Fixture | Scale | Base controller | EV transit median: base → preempt (s) | Improvement | ≥ 50 % | Recovered ≤ 180 s | Non-EV travel Δ | Gridlocked runs: base / preempt (induced) |
|---|---|---|---|---|---|---|---|---|---|
| no-yield | toy | 1.0 | fixed-time | 447 → 229 | 48.8 % | borderline | 88 % | −24.2 % | 0 / 0 (0) |
| no-yield | toy | 1.5 | fixed-time | 613 → 302 | **50.7 %** | **yes** | 72 % | −27.1 % | 0 / 0 (0) |
| no-yield | toy | 1.0 | **DQN** | 250 → 219 | 12.2 % | no (ceiling 31 %) | 98 % | −0.6 % | 0 / 0 (0) |
| no-yield | toy | 1.5 | **DQN** | 289 → 244 | 15.4 % | no | 86 % | −0.6 % | 0 / 0 (0) |
| no-yield | toy | 1.0 | IPPO (3 seeds) | 251 → 219 | 12.7 % | no (ceiling 31 %) | 97 % | −0.8 % | 0 / 0 (0) |
| no-yield | toy | 1.5 | IPPO (3 seeds) | 297 → 242 | 18.5 % | no | 84 % | −1.3 % | 0 / 0 (0) |
| no-yield | osm | 1.0 | fixed-time | 451 → 396 | 12.2 % | no | 53 % | +10.8 % | 0 / 2 (**2**) |
| no-yield | osm | 1.0 | **DQN** | 441 → 373 | 15.4 % | no | 68 % | +3.5 % | 2 / 2 (0) |
| yield | toy | 1.0 | fixed-time | 436 → 224 | 48.6 % | borderline | 88 % | −24.2 % | 0 / 0 (0) |
| yield | toy | 1.5 | fixed-time | 624 → 293 | **53.0 %** | **yes** | 72 % | −29.3 % | 1 / 0 (0) |
| yield | toy | 1.0 | **DQN** | 241 → 220 | 8.5 % | no (ceiling 28 %) | 99 % | −0.2 % | 0 / 0 (0) |
| yield | toy | 1.5 | **DQN** | 283 → 241 | 14.8 % | no | 85 % | −2.6 % | 0 / 0 (0) |
| yield | toy | 1.0 | IPPO (3 seeds) | 240 → 218 | 9.2 % | no (ceiling 28 %) | 97 % | −1.1 % | 0 / 0 (0) |
| yield | toy | 1.5 | IPPO (3 seeds) | 294 → 241 | 18.0 % | no | 81 % | −1.4 % | 0 / 0 (0) |
| yield | osm | 1.0 | fixed-time | 409 → 359 | 12.1 % | no | 57 % | +5.8 % | 2 / 2 (**1**) |
| yield | osm | 1.0 | **DQN** | 433 → 352 | 18.7 % | no | 70 % | −10.7 % | 5 / 1 (0) |

† **OSM with IPPO as base controller (guard on; reference only, not valid).** The IPPO baselines gridlock: 22 of 30 runs without yielding and 24 of 29 with it. EV improvements of 39.6 % and 59.5 % therefore mostly measure preemption un-jamming a jammed baseline. The 301b IPPO policies were trained on 1800 s episodes and do not hold up over 3600 s. In a separate check without EVs (OSM, 3600 s, seeds 1000–1009), all three IPPO seeds were worse than fixed-time: waiting 107–127 s vs 83 s. DQN was better, at 63 s.

**Spillback guard on vs off** (OSM, held-out seeds 1000–1009):

| Variant | Base controller | Guard off (default): improvement, induced gridlocks | Guard on: improvement, induced gridlocks |
|---|---|---|---|
| no-yield | fixed-time | 12.2 %, 2 | 10.3 %, 3 |
| no-yield | DQN | 15.4 %, 0 | 14.6 %, 0 |
| yield | fixed-time | 12.1 %, 1 | 6.9 %, 1 (n = 9) ‡ |
| yield | DQN | 18.7 %, 0 | 17.2 %, 2 |

On the 20 debug seeds (2000–2019, fixed-time) the guard reduced the induced gridlocks from 1 to 0. On the held-out seeds it was never better: the EV improvement was lower and the gridlocks were equal or more. ‡ With the guard on, SUMO 1.28 segfaulted deterministically in 2 OSM yield pairs (fixed-time seed 1005; IPPO seed 2 / seed 1008), so those pairs are excluded. With the guard off, all pairs ran.

**Physical ceiling** (near-empty network, demand scale 0.001, seeds 2000–2002, fixed-time; median EV transit):

| Variant | Fixture | No preemption | Preemption | Max. improvement vs the MARL baseline at 1.0 (DQN / IPPO) |
|---|---|---|---|---|
| no-yield | toy | 274 s | 173 s | 31 % / 31 % |
| no-yield | osm | 330 s | 255 s | 42 % / — (DQN baseline 441 s; IPPO baselines gridlock) |
| yield | toy | 172 s | 172 s | 28 % / 28 % |
| yield | osm | 214 s | 215 s | — |

How to read this:
- **Yielding (#5).** With SUMO's `bluelight` device, an EV with a free road **drives through red lights**: on the empty corridor it is as fast without preemption as with it. In traffic it still waits behind the queue in front of it. The device therefore mainly speeds up the baseline, and the gain from preemption shrinks (toy vs DQN at 1.0: 12.2 % → 8.5 %). Yielding does not change the conclusion on ≥ 50 % against MARL.
- **Against fixed-time** the corridor roughly halves EV transit on toy, and other traffic gets faster too (−24 % to −29 % travel time), because the untuned fixed-time plan is the bottleneck.
- **OSM** stays far from 50 % with every base controller (12–19 %). The route crosses 4 non-preempted background lights, and the placeholder demand is uncalibrated.

### 303: 15-min density forecast (rolling-origin backtest)

> **Fixture: toy_corridor. Relative improvement on a placeholder fixture, not the real digital twin.**

Setup:
- **Data:** 28 simulated days (IZUM-calibrated day-of-week factors and tidal peak ratio, 22 injected lane-closure incidents), 12 arterial approach detectors, 5-min bins.
- **Backtest:** target 15 min ahead; 14 training days + 14 test days; an origin every 15 min (1,343 origins); expanding window, daily refit.
- **Why not IZUM:** IZUM has no consecutive 15-min windows, so it serves only for calibration and a day-ahead check. Method: [`docs/forecasting.md`](docs/forecasting.md).

| Model | MAE | RMSE | MAPE % | MASE |
|---|---|---|---|---|
| naive | 2.35 | 4.04 | 26.6 | 0.951 |
| seasonal-naive (day) | 3.35 | 5.84 | 38.6 | 1.356 |
| seasonal-naive (week) | 2.49 | 4.68 | 26.9 | 1.009 |
| ETS (Holt-Winters) | 1.99 | 3.57 | 22.6 | 0.806 |
| **GBM** | **1.77** | **3.27** | **19.8** | **0.718** |

Density in veh/km/lane.

- **Criterion met.** GBM beats all baselines on MAE and RMSE, and has the lowest MAE on all 12 detectors (Wilcoxon p < 10⁻¹²⁰).
- **Bottleneck alerts (> 40 veh/km/lane in 15 min).** The Gaussian forecast alerts are weak: GBM recall is 0.07, and naive reaches F1 0.37. **Incident-aware classifier** (incident state from camera events, including spillback from downstream incidents): precision 0.70, recall 0.30, **F1 0.42** at P ≥ 0.5 (F1 0.45 at P ≥ 0.3). Without the incident features it reaches F1 0.23. Anticipating a jam's onset 15 min ahead stays rare (1–2/19). There are only 54 events, so these figures are uncertain. Details: [`docs/forecasting.md`](docs/forecasting.md) §4.2.
- **Supplementary IZUM day-ahead check (real counts, veh/h).** MAPE: naive 20.3 %, seasonal-naive (week) 15.5 %, GBM 14.4 %.
- Full results: `ai/runs/forecasting/toy_28d/backtest/summary.md`.

### 303: LLM decision support (grounded briefings from logs)

> **Synthetic logs from the placeholder toy_corridor fixture; not the real digital twin or real system logs.**

- **Data:** 20 SUMO scenarios of 1.5 h. They contain 32 injected incidents (accidents and lane closures, reported by a simulated camera), 17 emergency vehicles handled by 302 preemption, measured queue episodes, and 5 log-only sensor faults. A ground-truth manifest records what was injected.
- **Pipeline:** logs → fact sheet (F1…) → prompt (temperature 0, JSON) → grounding validator → one retry → template fallback. Method: [`docs/llm_agent.md`](docs/llm_agent.md).
| Provider | Incident recall | EV recall | Sensor faults | False incident alerts | Ungrounded | First attempt passes | Retries / fallbacks | Mean s |
|---|---|---|---|---|---|---|---|---|
| template (no model) | 32/32 | 17/17 | 5/5 | 0 | 0 | – | – | < 0.1 |
| **qwen3:4b-instruct** (local, default) | **32/32** | 15/17 | 5/5 | 0 | **0** | 18/20 | 2 / 0 | 13.5 |
| qwen3:8b (local) | 31/32 | 13/17 | 5/5 | 0 | 0 | 14/20 | 6 / 1 | 23.6 |

- **Accepted** (recall ≥ 0.9 and 0 ungrounded items) for both models. The validator is lexical: a miscounted "two" and some off-rule severities still pass (see the doc).
- **With forecast alerts** (`synthetic_v2`): the same 20 scenarios plus 66 online `forecast_alert` events from the incident-aware classifier. Of the 56 that could be checked, 32 were followed by a real exceedance.
  - *Template:* incidents 32/32, EVs 17/17, forecast alerts 63/66 (3 cut by the 15-alert cap), 0 ungrounded.
  - *`qwen3:4b-instruct`:* incidents 31/32, EVs 14/17, forecast alerts 46/66 (the model merges or skips some), **0 ungrounded**, first attempt 18/20, 2 template fallbacks, median 17 s per briefing.
- **Adversarial tests:** 13 cases are rejected (e.g. invented "Bornova", an invented road, wrong time, uncited number, unknown fact id, wrong intersection, accident claimed for a lane closure, injuries/fire).

## Open items

| Item | Status | When |
|---|---|---|
| [#4](https://github.com/Decuayer/feng497-smart-corridor/issues/4) Spillback-aware preemption (no preemption-induced gridlocks) | Deferred; the experimental guard ships off. **Must be solved before any real-network claim** | Real network + calibrated demand |
| IPPO retraining on 1 h (3600 s) episodes | Deferred. The 301b IPPO policies gridlock OSM over 1 h. **DQN is the main MARL controller** for 302 and reporting until then | Real network |
| Webster saturation flow | Sensitivity done (1500–1900). The toy peak ranking of DQN vs Webster depends on s; the OSM ranking does not. Measured values still requested from Ayça | Before the real-twin comparison |
| 301b NICE items: MAPPO-critic ablation, reward-weight sweep | Skipped for now (decision) | — |
| Incident-aware forecast alerts for **accidents** (stopped vehicles) | Open. The classifier was trained on lane closures only, so online only `lane_blocked` detections feed it | Needs accident training data (or the real twin) |

## Tests

| Suite | Count | Covers |
|---|---|---|
| `tests/unit` (CI) | 145 | **303:** forecasting (no leakage, metrics, alerts, IZUM) and LLM decision support (facts, grounding, 13 adversarial cases and 2 regression cases, retry/fallback, clients); config limit enforcement, phase-machine timing (incl. Hypothesis property test), safety-monitor rules, TLS/foe extraction, masks (property test), observations, reward (both S definitions), PPO GAE/masking/save-load, Webster maths, demand determinism, tripinfo parsing, `signal_command` schema |
| `tests/integration` (`-m sumo`) | 24 | **303:** one simulated day with an incident; synthetic-log scenarios (accident, lane closure); **Drift regression** (0 mismatches over 3600 s, both fixtures, keep-only / fixed-time / random legal actions, both all-red modes, every light on the `"online"` program), PettingZoo API, determinism, cumulative arrivals == tripinfo, Webster safety, `signal_command` log; **emergency corridor**: preemption on both fixtures (all six intersections pre-cleared, rank ≤ 2, logs/commands schema-valid), MARL handback and KEEP-only masks, external V2I message intake (unverified rejected), hold budget |

## Requests to teammates

| To | Request | Needed for |
|---|---|---|
| **Öykü Doğa Dabak** | SUMO TLS ids of the six pilot intersections and the order of the 3 km emergency corridor. Please also confirm the DRAFT candidates in `shared/contracts/intersections.yaml` (`dokuz_eylul` = Basmane; `14455843` = Alsancak Station; `joinedS_12610689253_…` = Çankaya; `joinedS_5306649169_…` = Konak Pier) | Real-network agents, 302 corridor KPI |
| **Ayça Avcı** | Saturation flow (veh/h/lane) and lost-time values, ideally per intersection/approach, for the Webster baseline (currently 1800 veh/h/lane and 4 s per phase, ASSUMPTION) | 301 Webster baseline, fallback mode |
| **Ayça Avcı** | Saturation flow for Webster: the assumed 1800 veh/h/lane performed worse than fixed-time on the OSM placeholder in 301b (+11.1 % waiting at demand 1.0, +16.6 % at 1.5). A calibrated value per approach is needed before the real-twin comparison | 301b/real-twin Webster benchmark, fallback mode |
| **Tolga Uçar** | `phase_id` format on the ESP32, and any **phase-order constraints** (must phases follow a fixed cycle? can phases be skipped? minimum intergreen per movement?). For 302: does the ESP32 accept a phase *hold* (repeated command for the same phase) and preemption commands mid-cycle? | `signal_command`, `phase_order` free vs cyclic, preemption |
| **Ario Bashiri** | Confirm or change the DRAFT schemas `signal_command`, `system_log_event` and `emergency_request`, and the transport (MQTT vs REST/WebSocket). 302 now emits all three (examples in `ai/runs/emergency/*/302_acceptance/logs/`) | 302 intake, 303 logs, command output |
| **Nihat Efe Kargı & Ario Bashiri** | Where YOLO inference runs: edge (Jetson/RPi, per the spec) or central (per the team diagrams)? | Telemetry latency and topics |

## Known issues (legacy prototype in `prototype/`)

The prototype is kept unchanged for reference. Each issue is fixed in the new `corridor_ai` package:

| # | Prototype issue | Fixed in `corridor_ai` by |
|---|---|---|
| 1 | **Controller did not control the signals**: `setPhase` without pinning, 239/360 (66 %) phase mismatches | Phase machine + `setRedYellowGreenState` ("online" program); drift regression test, 0 mismatches |
| 2 | **"−79.7 % waiting" result invalid** (hard-coded in `plot_results.py`; `evaluate.py` gave −75.7 %; both affected by #1) | New `evaluate.py` with seeds, CIs and disclaimers (results above) |
| 3 | Yellow 6 s, no all-red, no max green, Montrö 6 s green | Phase machine (3 s / 1 s / 10–60 s) + independent safety monitor; min-green clamping in the fixed-time plan |
| 4 | "Fixed-time" baseline was SUMO's default programs (Lozan actuated) | True fixed-time plan (documented cycles) + Webster; actuated reported only as a reference |
| 5 | `completed_trips` counted only the last step's arrivals | Cumulative arrivals + tripinfo; test asserts they are equal |
| 6 | No seeds, scale mismatch between train and eval, no TensorBoard | Seed scheme, same scale per scenario, TensorBoard logging |
| 7 | Hard-coded observation sizes and reward weights | Derived from the TLS model; all weights in YAML |
| 8 | Only 3 of 6 intersections | 6 agents on both fixtures (3 OSM candidates DRAFT) |
| 9 | Network extent larger than the pilot bbox | All 29 lights lie inside the pilot bbox; a cropped pilot fixture is a NICE item |
| 10 | Keep/Switch only | KEEP + switch-to-any-phase with masking (extend / shorten / switch) |
| 11 | Team-summed reward | Per-agent reward and per-agent GAE |
| 12 | Lint excluded | Prototype stays excluded from lint; the new package is linted |
