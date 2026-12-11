# Izmir Smart Corridor: AI module results report v0.3 (TASK-301, 302, 303)

> **All results are relative improvements on placeholder simulation networks (toy_corridor, osm_corridor, osm_corridor_v1), not the real digital twin.** Built 2026-12-12 by `python -m corridor_ai.reporting.build_report` from the measured outputs in `ai/runs/` only; no number is estimated. Decimal separator: point.

## 1. Executive summary

Of 15 criteria and KPIs, **5 are met, 7 partially met, 1 not met and 2 not yet measurable**. In one sentence each: the safety layer works (0 violations in every run); on the rebuilt OSM network (v1) DQN and IPPO beat fixed-time and Webster on every seed at every demand, but in the calibrated morning peaks (new in v0.3) the entries saturate and the controllers differ by only a few per cent; the emergency green wave never reaches 50 % on v1 (best 38 % with all 11 lights against fixed-time), and extending it from the 6 pilots to all 11 lights of the route roughly doubles its gain; forecasting and the LLM briefings meet their criteria on simulated and synthetic data.

**Table 1 (T00_scorecard). Scorecard: every acceptance criterion and proposal KPI**

| Task | Criterion | Target | Measured result | Condition | Status | Explanation |
|---|---|---|---|---|---|---|
| 301 | MARL state/action/reward modelled and trained in PyTorch | working training on the corridor | 22 training runs (IPPO and DQN), three networks; every run ends better than its first evaluation (Tables B4, V5) | toy + OSM placeholders | ✅ met | Policies train and beat fixed-time in most conditions. |
| 301 | Loss and cumulative-reward curves documented in TensorBoard | plots exist | TensorBoard logs for all 22 runs; Figures F03–F05, F16 | – | ✅ met | Curves reproduced in this report from the TensorBoard files. |
| 301 | KPI intersection waiting 85 → 55 s | −35 % vs fixed-time | DQN on OSM v1 -39 % (p = 0.0020), vs Webster -17 %. Earlier: DQN: toy -84 %, OSM -15 % (p = 0.0020); vs Webster on OSM -24 % | demand 1.0, 10 seeds, 30 min; v1: 1 h | 🟡 partially met | The number is reached on v1 and toy, but both fixed-time plans are untuned; the real plans are needed to confirm it. |
| 301 | KPI peak travel time 24.5 → 17.0 min | −31 % vs fixed-time at peak | DQN on OSM v1 -18 %. Earlier: DQN at peak: toy -38 %, OSM +7 % (not significant) | demand 1.5, 10 seeds; v1: 1 h | 🟡 partially met | Met on toy; a clear but smaller gain on v1. |
| 301 | KPI CO₂ 185 → 148 g/km | −20 % vs fixed-time | DQN on OSM v1 -6.6 %. Earlier: DQN: toy -31 %, OSM -0.8 % | demand 1.0, 10 seeds; v1: 1 h | 🟡 partially met | Large cut on toy, a small one on v1. |
| 301 | Open item: IPPO holds up over a 1-h horizon | no worse than fixed-time over 1 h | stress peak: training stalled in 0 % of episodes; evaluation travel +1.4 % vs fixed-time. OSM v1, 1.0: IPPO 29 s vs fixed-time 46 s (-37 %, 10/10 seeds). Earlier: OSM 1.0: IPPO 1-h-trained 112 s vs fixed-time 83 s (+34 %, 3/10 seeds); DQN 63 s | 1-h horizon, 10 seeds | 🟡 partially met | The training stall did not return under heavy jams on v1; IPPO is still slightly worse than fixed-time in the saturated peaks, and DQN stays the main learned controller. |
| 301/302 | Signal safety limits, no conflicting greens | 0 violations | 0 violations, 0 drift in 9,664 runs/episodes | all families (Table A2) | ✅ met | Independent monitor; hardware interlock remains authoritative. |
| 302 | EV transit ≥ 50 % shorter than baseline on the 3 km corridor | ≥ 50 % | OSM v1, 11-light green wave: vs fixed-time 34 % / 38 % (demand 1.0 / 1.5), vs DQN 23 % / 27 %; 6 lights vs fixed-time 17 % / 18 %. Earlier: vs fixed-time: toy 50.7 % (peak), 48.8 % (normal); vs DQN ≤ 15.4 %; OSM vs DQN 14.6 % | 10 seeds × 10 EVs, 1 h; v1: 10 seeds, yield and no-yield | 🟡 partially met | Not reached on v1 in any of 32 conditions; met only on toy at peak against fixed-time. |
| 302 | KPI EV transit 12.0 → 4.5 min over 3 km | −62.5 % | best valid on OSM v1: 38.3 %; best valid: 53.0 % | toy, fixed-time base | ❌ not met | Even the best case is about 53 %; absolute minutes are not comparable on placeholder networks. |
| 302 | Safe, smooth hand-back to MARL after the EV | 0 violations; queues recover | OSM v1: 0 violations, 0 induced gridlocks in 1,250 runs; recovered ≤ 180 s: 57–98 %. Earlier: 0 violations; recovered ≤ 180 s: 81–99 % (toy, learned base), 49–65 % (OSM, fixed-time and DQN base); 4 preemption-induced gridlocks with the guard on, 3 with it off (OSM, fixed-time base) | 302 rerun | 🟡 partially met | Safe everywhere and no induced gridlock on v1; recovery within 180 s is not reached for every release, least at demand 1.5. |
| 303 | 15-min density forecast validated | beat naive and seasonal-naive | GBM MAE 1.77 vs naive 2.35 veh/km/lane; best on 12/12 detectors | 28 simulated days, IZUM-calibrated | ✅ met | Also best on real IZUM day-ahead counts (MAPE 14.4 %). |
| 303 | Predict bottlenecks in advance | useful alerts | best F1 0.45 (precision 0.57, recall 0.37) | 54 events, toy | 🟡 partially met | Works for lane closures; onsets rarely caught; accident-aware alerts open. |
| 303 | LLM produces anomaly and accident summaries from logs | recall ≥ 0.9, 0 ungrounded | qwen3:4b-instruct: incidents 32/32, EVs 15/17, 0 ungrounded; adversarial errors rejected: 14/14 | 20 synthetic scenarios | ✅ met | On synthetic logs; real system logs not available yet. |
| all | Validation on the real digital twin | real network + calibrated demand | not measured | – | ⏳ not yet measurable | Network, TLS ids and O/D from the simulation module are pending; onboarding kit is ready. |
| – | KPI edge inference < 85 ms, fail-safe < 35 ms | < 85 ms / < 35 ms | not measured | – | ⏳ not yet measurable | Belongs to the edge and hardware modules, not the AI module. |

*How to read:* One row per criterion; KPI targets are converted to relative changes because the placeholder networks do not reproduce the absolute baseline values (e.g. 24.5 min).  
*What it shows:* Safety, training, forecasting and the LLM meet their criteria; the waiting KPI is reached on toy and v1, against untuned fixed-time plans; the emergency corridor meets ≥ 50 % only against fixed-time at peak; nothing is validated on the real twin yet.  
*Source:* `sections 3–6 of this report`, `ai/docs/tasks_tr.md`, `README.md (KPI targets)` · *CSV:* `tables/T00_scorecard.csv`

## 2. Experimental setup

All experiments run in SUMO 1.28 with the `corridor_ai` package. Nothing was tested on live municipal controllers. **All three networks are placeholders**: the team's real digital twin (network, calibrated demand) is not delivered yet, so every number below is a *relative* comparison between controllers on the same placeholder network.

**Table 2 (T01_fixtures). Simulation networks (fixtures) used in this report**

| Fixture | Network | Demand | Why placeholder |
|---|---|---|---|
| toy_corridor | 6 signalised junctions in a line, 3.0 km, netconvert 2-phase plans (fixed-time = untuned 42 s / 42 s split) | synthetic corridor + cross flows | not a real network; fixed-time plan is untuned, so Webster is the fair reference |
| osm_corridor | OSM extract of the Alsancak–Konak pilot area, 29 lights, 6 agents (3 TLS ids are DRAFT candidates), corridor 2.04 km / 3.18 km | PLACEHOLDER corridor-focused random trips (not calibrated to IZUM) | TLS ids unconfirmed by the simulation owner; demand uncalibrated; 4 non-agent lights on the EV route |
| osm_corridor_v1 | rebuilt OSM network of the same area (new in v0.2): 24 lights, 6 agents, squares joined into one junction each, corridor 3.54 km (Konak → Alsancak) | same placeholder rates as osm_corridor (not calibrated to IZUM) | signal plans synthesized (equal split, 90 s), not the municipality's; pilot mapping is DRAFT; demand uncalibrated |

*How to read:* One row per network; 'why placeholder' says what is missing for real-world claims.  
*What it shows:* The toy corridor is a clean 6-junction test bed; the OSM corridor uses the real street layout of the pilot area but invented demand.  
*Source:* `ai/configs/fixtures.yaml`, `ai/sim_fixtures/` · *CSV:* `tables/T01_fixtures.csv`

**Table 3 (T02_controllers). Controllers compared, in plain language**

| Controller | Description |
|---|---|
| Fixed-time | Every light repeats the same timetable regardless of traffic (today's typical system). Greens clamped to 10–60 s. |
| Webster | Classical traffic-engineering formula: green times proportional to measured flows; assumes a saturation flow of 1800 veh/h/lane (ASSUMPTION, swept 1500–1900). |
| IPPO | Learned policy (PPO, one shared network for the 6 intersections). Trained 3 times with different random seeds; 'mean of 3' averages them. |
| DQN | Learned policy (Double DQN, shared network). Trained once (seed 0) on toy and osm_corridor, 3 times on osm_corridor_v1. |
| SUMO actuated (reference) | SUMO's built-in programs; shown once as a reference only, because they do not respect the safety limits. |

*How to read:* Same order in every table and figure: Fixed-time, Webster, IPPO, DQN.  
*What it shows:* Two classical baselines and two learned (reinforcement-learning) controllers. All of them go through the same safety layer.  
*Source:* `ai/docs/signal_control.md`, `ai/docs/mdp_formulation.md` · *CSV:* `tables/T02_controllers.csv`

**Table 4 (T03_metrics). Metrics and their meaning**

| Metric | Unit | Definition |
|---|---|---|
| Mean waiting | s/veh | Time a vehicle stands still (speed < 0.1 m/s), averaged over vehicles that departed after the warm-up (unfinished ones included). |
| Travel time | s/veh | Departure to arrival (or to the end of the run). |
| Time loss | s/veh | Travel time minus the time at desired free speed. |
| Stops | per veh | Number of times a vehicle comes to a halt. |
| CO₂ | g/km | SUMO HBEFA emission model, total CO₂ / total distance. |
| Completed trips / unfinished | veh | Vehicles that arrived / were still on the road at the end. |
| Teleports | veh | SUMO removes a vehicle stuck for 300 s; a gridlock signal. |
| Safety violation | count | Independent monitor: conflicting greens, green < 10 s or > 60 s, yellow ≠ 3 s, all-red ≠ 1 s, wrong phase order. |
| Drift | count | Seconds in which SUMO shows a different signal state than the controller commanded. |
| EV transit | s | Emergency vehicle time over the KPI route; improvement = 1 − median(with preemption) / median(without). |
| Recovered ≤ 180 s | % | Share of preemption releases after which the intersection queue returns to the matched no-preemption run within 180 s. |
| Gridlocked run | count | Not every EV arrived within the 1-h horizon. |
| MAE / RMSE / MAPE / MASE | veh/km/lane, %, – | Forecast errors; MASE < 1 = better than the in-sample naive forecast. |
| Precision / recall / F1 | 0–1 | Share of alerts that were right / share of events that were alerted / their harmonic mean. |
| 95 % CI | same as metric | t-interval of the mean over seeds. |
| Wilcoxon p | – | Paired signed-rank test over the same seeds; p < 0.05 = significant. With 10 seeds the smallest possible p is 0.002. |

*How to read:* Lower is better for times, stops, CO₂, teleports and errors; higher for completed trips, recall, precision and F1.  
*What it shows:* Each metric has a one-line definition.  
*Source:* `ai/src/corridor_ai/sim/metrics.py`, `ai/src/corridor_ai/emergency/evaluate.py`, `ai/src/corridor_ai/forecasting/backtest.py` · *CSV:* `tables/T03_metrics.csv`

**Seeds and demand.** Learned controllers were trained on seeds 0–2 (DQN on toy and osm_corridor: 0 only) with random demand scales 0.8–1.3 per episode, and evaluated on 10 held-out seeds (1000–1009) at demand scales 0.7 (light), 1.0 (normal) and 1.5 (peak). Signal-control runs last 1800 s (30 min) after a 300 s warm-up unless stated otherwise; emergency runs last 3600 s with 10 emergency vehicles (EVs). **Statistics.** Mean ± 95 % confidence interval over seeds; paired Wilcoxon signed-rank test on the same seeds (no multiple-comparison correction, so a single p ≈ 0.04 among many tests is weak evidence). 'Seeds won' = in how many of the 10 seeds the controller had the lower value. **Signal safety limits** for every controller: min green 10 s, max green 60 s, yellow 3 s, all-red 1 s.

## 3. Correctness and safety (all experiment families)

**Table 5 (A1_prototype_vs_new). Prototype vs new signal layer: does the controller really control the lights?**

| Layer | Checks | Phase mismatches | Share (%) | Yellow / all-red |
|---|---|---|---|---|
| Legacy prototype (setPhase, not pinned) | 360 | 239 | 66 | 6 s / none |
| New signal layer (phase machine), drift regression test | 3600 s × 2 fixtures × 5 modes | 0 | 0 | 3 s / 1 s |
| New signal layer, every evaluation and training run in this report | 9664 runs/episodes | 0 | 0 | 3 s / 1 s |
| SUMO actuated programs (reference, 301a) | 10 runs | n/a (SUMO drives the lights) | – | 276 violations per run |

*How to read:* A phase mismatch is a moment when the light SUMO shows differs from what the controller believes it set.  
*What it shows:* In the old prototype the controller was out of sync in 239 of 360 checks (66 %), so its old results did not measure the learned policy. The new layer has 0 mismatches everywhere.  
*Note:* Re-measured for this report with `python -m corridor_ai.reporting.prototype_drift` (600 s, keep-only, 3 agents, 1.3 s wall time); identical to the value in ai/docs/signal_control.md.  
*Source:* `ai/runs/reporting/prototype_drift.json`, `ai/runs/eval/toy_corridor/301a_smoke` · *CSV:* `tables/A1_prototype_vs_new.csv`

**Table 6 (A2_safety_by_family). Safety violations and drift in every experiment family**

| Family | Runs | Safety violations | Drift (mismatches) | Source |
|---|---|---|---|---|
| 301a smoke training (episodes) | 20 | 0 | 0 | ai/runs/ppo_ippo/toy_corridor/301a_* |
| 301a evaluation (toy, 1.0) | 30 | 0 | 0 | ai/runs/eval/toy_corridor/301a_smoke |
| 302 OSM smoke training (episodes) | 40 | 0 | 0 | ai/runs/ppo_ippo/osm_corridor/302_* |
| 301b training, IPPO 6 runs + DQN 2 runs (episodes) | 2,100 | 0 | 0 | ai/runs/{ppo_ippo,dqn}/*/301b_* |
| 301b evaluation (2 fixtures × 3 demands × 6 controllers × 10 seeds) | 360 | 0 | 0 | ai/runs/eval/*/301b_final |
| 301b 1-h horizon diagnostic (OSM, 1.0) | 50 | 0 | 0 | ai/runs/eval/osm_corridor/301b_horizon3600 |
| Webster saturation-flow sweep | 200 | 0 | 0 | ai/runs/eval/webster_sensitivity |
| IPPO 1-h training (episodes) | 1,800 | 0 | 0 | ai/runs/ppo_ippo/*/ippo1h_* |
| IPPO 1-h evaluation (1-h horizon) | 540 | 0 | 0 | ai/runs/eval/*/ippo1h_final |
| v1 training, IPPO 3 runs + DQN 3 runs (episodes) | 1,350 | 0 | 0 | ai/runs/{ppo_ippo,dqn}/osm_corridor_v1/v1six_* |
| v1 evaluation, 1-h horizon (3 demands × 8 controllers × 10 seeds) | 240 | 0 | 0 | ai/runs/eval/osm_corridor_v1/v1six_final |
| v1 morning peaks, 1-h horizon (2 peaks × 8 controllers × 10 seeds) | 160 | 0 | 0 | ai/runs/eval/osm_corridor_v1_{am_peak,am_peak_stress}/v1b_final/results.csv |
| IPPO stall probe on am_peak_stress, 3 runs (episodes) | 180 | 0 | 0 | ai/runs/ppo_ippo/osm_corridor_v1_am_peak_stress/v1b_probe_ppo_seed* |
| 302 on v1 (4 bases × 2 demands × yield/no-yield × 6/11 lights) | 1,250 | 0 | 0 | ai/runs/emergency/osm_corridor_v1/v1b_302_noyield_corridor, ai/runs/emergency/osm_corridor_v1/v1b_302_noyield_six, ai/runs/emergency/osm_corridor_v1/v1b_302_yield_corridor, ai/runs/emergency/osm_corridor_v1/v1b_302_yield_six |
| 302 acceptance (first run, no hold budget) | 120 | 0 | 0 | ai/runs/emergency/osm_corridor, ai/runs/emergency/toy_corridor |
| 302 acceptance | 120 | 0 | 0 | ai/runs/emergency/osm_corridor, ai/runs/emergency/toy_corridor |
| 302 rerun matrix (guard on) | 596 | 0 | 0 | ai/runs/emergency/osm_corridor/302r_noyield, ai/runs/emergency/osm_corridor/302r_yield, ai/runs/emergency/toy_corridor/302r_noyield, ai/runs/emergency/toy_corridor/302r_yield |
| 302 rerun, guard off (OSM) | 80 | 0 | 0 | ai/runs/emergency/osm_corridor/302r_noyield_guard_off, ai/runs/emergency/osm_corridor/302r_yield_guard_off |
| 302 empty-corridor ceiling | 24 | 0 | 0 | ai/runs/emergency/osm_corridor/302r_noyield, ai/runs/emergency/osm_corridor/302r_yield, ai/runs/emergency/toy_corridor/302r_noyield, ai/runs/emergency/toy_corridor/302r_yield |
| 302 debug seeds (guard, exit variants, timing) | 336 | 0 | 0 | ai/runs/emergency/osm_corridor, ai/runs/emergency/osm_corridor/debug_exit_lookahead, ai/runs/emergency/osm_corridor/debug_exit_none, ai/runs/emergency/osm_corridor/debug_guard_false, ai/runs/emergency/osm_corridor/debug_guard_true, ai/runs/emergency/toy_corridor, ai/runs/emergency/toy_corridor/debug_toy_guard_off, ai/runs/emergency/toy_corridor/debug_toy_guard_on |
| 303 simulated detector days | 28 | 0 | 0 | ai/runs/forecasting/toy_28d/manifest_day*.json |
| 303 synthetic log scenarios (synthetic_v1) | 20 | 0 | 0 | ai/runs/decision_support/synthetic_v1/scenario_*/manifest.json |
| 303 synthetic log scenarios (synthetic_v2) | 20 | 0 | 0 | ai/runs/decision_support/synthetic_v2/scenario_*/manifest.json |
| Total | 9,664 | 0 | 0 |  |

*How to read:* One row per family; 'Runs' counts simulation runs (or training episodes where stated). SUMO's actuated reference is excluded (see A1).  
*What it shows:* Across 9664 runs and training episodes, the independent monitor counted 0 safety violations and 0 drift mismatches.  
*Source:* `see 'Source' column` · *CSV:* `tables/A2_safety_by_family.csv`

**Table 7 (A3_tests_history). Size of the ai test suite after each merged PR**

| PR | Date | Commit | Unit tests | SUMO tests | Total | Stated in PR |
|---|---|---|---|---|---|---|
| #1 | 2026-11-25 | a8385ba | 66 | 14 | 80 | 66 + 14 |
| #2 | 2026-11-25 | d20c45f | 66 | 14 | 80 | – |
| #3 | 2026-11-25 | de74835 | 76 | 19 | 95 | 95 (76 + 19) |
| #6 | 2026-11-25 | 17c2787 | 76 | 19 | 95 | – |
| #7 | 2026-11-30 | e48a244 | 84 | 20 | 104 | 104 |
| #8 | 2026-11-30 | 3b1c56c | 99 | 21 | 120 | 120 |
| #9 | 2026-11-30 | a58d48c | 145 | 24 | 169 | 169 (145 + 24) |
| #11 | 2026-11-30 | 79af5c7 | 145 | 24 | 169 | – |
| #13 | 2026-11-30 | 2345325 | 150 | 25 | 175 | 150 unit |
| #14 | 2026-11-30 | 4802a14 | 155 | 25 | 180 | 150 unit |
| #15 | 2026-11-30 | dc478a1 | 157 | 25 | 182 | 147 unit |
| #16 | 2026-12-01 | dd3150a | 157 | 25 | 182 | – |
| #12 | 2026-12-01 | e8b9640 | 159 | 26 | 185 | 147 unit |
| #18 | 2026-12-10 | 7523867 | 172 | 36 | 208 | – |
| #17 | 2026-12-10 | f1b2db0 | 181 | 36 | 217 | – |
| #19 | 2026-12-10 | b38a569 | 181 | 36 | 217 | – |
| #20 | 2026-12-10 | 8405b21 | 183 | 36 | 219 | – |
| #21 | 2026-12-10 | aa9bcd7 | 183 | 36 | 219 | – |
| #22 | 2026-12-10 | 046ef08 | 183 | 36 | 219 | – |
| #23 | 2026-12-10 | df57393 | 183 | 36 | 219 | – |
| #24 | 2026-12-10 | 80454ce | 183 | 36 | 219 | – |
| #26 | 2026-12-10 | 3b215eb | 195 | 41 | 236 | – |
| #25 | 2026-12-10 | 05f5e3d | 202 | 41 | 243 | – |
| #27 | 2026-12-11 | bf8d4cd | 202 | 41 | 243 | – |
| #28 | 2026-12-11 | e077534 | 204 | 43 | 247 | – |
| #29 | 2026-12-11 | 37d59d2 | 204 | 43 | 247 | – |
| #30 | 2026-12-11 | 4c239aa | 204 | 43 | 247 | – |
| #31 | 2026-12-11 | 757f918 | 204 | 43 | 247 | – |
| #32 | 2026-12-11 | afe1837 | 206 | 43 | 249 | – |
| #33 | 2026-12-11 | 37db96e | 207 | 46 | 253 | – |

*How to read:* Counted by collecting the tests at each merge commit on develop (nothing is run); 'Stated in PR' is the number in the PR description.  
*What it shows:* The suite grew from 80 to 253 tests. PR descriptions that differ from the measured count quote the branch before sibling PRs were merged.  
*Source:* `git history of develop`, `gh pr view <n>` · *CSV:* `tables/A3_tests_history.csv`

**Table 8 (A4_tests_current). Current test run on this branch**

| Suite | Total | Passed | Failed | Skipped | Time (s) |
|---|---|---|---|---|---|
| unit | 210 | 210 | 0 | 0 | 10 |
| sumo | 46 | 46 | 0 | 0 | 106 |

*How to read:* 'unit' runs without SUMO (also in CI); 'sumo' needs SUMO and includes the drift regression test.  
*What it shows:* 256 of 256 tests pass (0 failed).  
*Source:* `cd ai && python -m pytest tests -m 'not sumo' / -m sumo` · *CSV:* `tables/A4_tests_current.csv`

## 4. TASK-301: adaptive signal control

### 4.1 Main result: osm_corridor_v1 (new in v0.2)

osm_corridor_v1 is the rebuilt network of the same area: 24 lights, squares joined into one junction each, no teleports under fixed-time control at demand 1.0. Demand rates are those of the old osm_corridor. IPPO (3 seeds × 300 episodes of 1 h) and DQN (3 seeds × 150 episodes of 30 min) were trained from scratch with the same settings as before. Evaluation: 10 held-out seeds, 1 h after warm-up. The calibrated morning peaks are in 4.7, the IPPO stall check in 4.8 and the emergency corridor on v1 in 5.5 (all new in v0.3); the forecast (303) was not rerun on v1.

**Table 9 (V1_metrics). v1: all traffic metrics per controller and demand (10 seeds, 1 h)**

| Demand | Controller | Mean waiting (s/veh) | Travel time (s/veh) | Time loss (s/veh) | Stops (per veh) | CO₂ (g/km) | Completed trips (veh) | Unfinished (veh) | Teleports (veh) |
|---|---|---|---|---|---|---|---|---|---|
| 0.7 | Fixed-time | 40.5 ± 0.9 | 213.8 ± 1.8 | 72.0 ± 1.3 | 1.82 ± 0.03 | 261.2 ± 0.8 | 2657 ± 33 | 69 ± 6 | **0.0 ± 0.0** |
| 0.7 | Webster | 27.8 ± 0.7 | 200.5 ± 1.7 | 58.7 ± 1.2 | 1.79 ± 0.04 | 250.5 ± 0.9 | 2664 ± 33 | 62 ± 6 | **0.0 ± 0.0** |
| 0.7 | IPPO (mean of 3 seeds) | 25.5 ± 0.6 | 197.5 ± 1.5 | 55.6 ± 1.0 | 1.69 ± 0.03 | 247.1 ± 0.7 | 2665 ± 33 | 61 ± 6 | **0.0 ± 0.0** |
| 0.7 | DQN (mean of 3 seeds) | **24.8 ± 0.5** | **196.4 ± 1.4** | **54.4 ± 0.9** | **1.60 ± 0.03** | **245.5 ± 0.7** | **2667 ± 33** | **59 ± 6** | 0.1 ± 0.2 |
| 1.0 | Fixed-time | 46.2 ± 1.4 | 222.9 ± 2.5 | 80.9 ± 1.9 | 2.06 ± 0.04 | 269.7 ± 1.5 | 3773 ± 25 | 110 ± 8 | **0.0 ± 0.0** |
| 1.0 | Webster | 33.9 ± 1.5 | 209.9 ± 2.6 | 68.2 ± 2.1 | 2.10 ± 0.06 | 259.5 ± 1.6 | 3792 ± 22 | 100 ± 6 | 0.1 ± 0.2 |
| 1.0 | IPPO (mean of 3 seeds) | 29.2 ± 0.6 | 203.8 ± 1.7 | 62.1 ± 1.0 | 1.93 ± 0.03 | 253.8 ± 0.7 | 3797 ± 22 | 95 ± 8 | 0.1 ± 0.2 |
| 1.0 | DQN (mean of 3 seeds) | **28.2 ± 0.6** | **202.3 ± 1.6** | **60.5 ± 0.9** | **1.82 ± 0.03** | **251.9 ± 0.6** | **3799 ± 23** | **93 ± 7** | 0.0 ± 0.1 |
| 1.5 | Fixed-time | 85.4 ± 7.6 | 275.8 ± 8.2 | 134.0 ± 8.3 | 3.32 ± 0.17 | 315.7 ± 6.8 | 5443 ± 36 | 331 ± 34 | 8.4 ± 2.9 |
| 1.5 | Webster | 93.5 ± 8.6 | 284.3 ± 10.5 | 143.3 ± 9.9 | 3.81 ± 0.24 | 323.7 ± 7.6 | 5414 ± 51 | 381 ± 30 | 12.5 ± 7.9 |
| 1.5 | IPPO (mean of 3 seeds) | 47.1 ± 1.5 | 231.3 ± 2.7 | 90.2 ± 2.4 | 2.84 ± 0.10 | 280.2 ± 2.0 | 5652 ± 27 | 204 ± 14 | 3.8 ± 1.4 |
| 1.5 | DQN (mean of 3 seeds) | **44.2 ± 1.2** | **226.4 ± 2.0** | **85.3 ± 1.8** | **2.56 ± 0.07** | **275.4 ± 1.6** | **5671 ± 27** | **187 ± 9** | **3.7 ± 1.6** |

*How to read:* IPPO and DQN are the per-seed mean of 3 policies; mean ± 95 % CI over 10 seeds; bold = best value within each demand level.  
*What it shows:* DQN waits least at every demand, IPPO is close behind. At demand 1.0: fixed-time 46.2 s, Webster 33.9 s, IPPO 29.2 s, DQN 28.2 s. At peak, Webster is worse than fixed-time.  
*Source:* `ai/runs/eval/osm_corridor_v1/v1six_final/results.csv` · *CSV:* `tables/V1_metrics.csv`

**Table 10 (V2_significance). v1: every controller vs fixed-time and vs Webster (paired over 10 seeds)**

| Demand | Controller | vs | Δ waiting (%) | p (waiting) | Seeds won (waiting) | Δ travel (%) | p (travel) | Seeds won (travel) |
|---|---|---|---|---|---|---|---|---|
| 0.7 | Webster | Fixed-time | -31.3* | 0.0020 | 10/10 | -6.2* | 0.0020 | 10/10 |
| 0.7 | IPPO (mean of 3 seeds) | Fixed-time | -37.0* | 0.0020 | 10/10 | -7.6* | 0.0020 | 10/10 |
| 0.7 | DQN (mean of 3 seeds) | Fixed-time | -38.8* | 0.0020 | 10/10 | -8.2* | 0.0020 | 10/10 |
| 0.7 | IPPO (mean of 3 seeds) | Webster | -8.3* | 0.0020 | 10/10 | -1.5* | 0.0020 | 10/10 |
| 0.7 | DQN (mean of 3 seeds) | Webster | -10.8* | 0.0020 | 10/10 | -2.1* | 0.0020 | 10/10 |
| 1.0 | Webster | Fixed-time | -26.6* | 0.0020 | 10/10 | -5.8* | 0.0020 | 10/10 |
| 1.0 | IPPO (mean of 3 seeds) | Fixed-time | -36.8* | 0.0020 | 10/10 | -8.6* | 0.0020 | 10/10 |
| 1.0 | DQN (mean of 3 seeds) | Fixed-time | -38.8* | 0.0020 | 10/10 | -9.2* | 0.0020 | 10/10 |
| 1.0 | IPPO (mean of 3 seeds) | Webster | -13.9* | 0.0020 | 10/10 | -2.9* | 0.0020 | 10/10 |
| 1.0 | DQN (mean of 3 seeds) | Webster | -16.7* | 0.0020 | 10/10 | -3.6* | 0.0020 | 10/10 |
| 1.5 | Webster | Fixed-time | +9.5* | 0.0020 | 0/10 | +3.1* | 0.0020 | 0/10 |
| 1.5 | IPPO (mean of 3 seeds) | Fixed-time | -44.8* | 0.0020 | 10/10 | -16.2* | 0.0020 | 10/10 |
| 1.5 | DQN (mean of 3 seeds) | Fixed-time | -48.2* | 0.0020 | 10/10 | -17.9* | 0.0020 | 10/10 |
| 1.5 | IPPO (mean of 3 seeds) | Webster | -49.6* | 0.0020 | 10/10 | -18.6* | 0.0020 | 10/10 |
| 1.5 | DQN (mean of 3 seeds) | Webster | -52.7* | 0.0020 | 10/10 | -20.4* | 0.0020 | 10/10 |

*How to read:* Δ = change of the mean (negative = better); * = Wilcoxon p < 0.05; 0.0020 is the smallest p possible with 10 seeds.  
*What it shows:* IPPO and DQN beat both baselines on every seed, at every demand, in waiting and in travel time.  
*Note:* v1's fixed-time plan is a synthesized equal split, not the municipality's timing, and Webster uses an assumed, unswept saturation flow (1800 veh/h/lane). Both may make the learned controllers look better than they would against tuned plans.  
*Source:* `ai/runs/eval/osm_corridor_v1/v1six_final/results.csv` · *CSV:* `tables/V2_significance.csv`

![F15_v1_waiting](figures/F15_v1_waiting.png)

*Figure 1 (F15_v1_waiting). Mean waiting time per vehicle ± 95 % CI on osm_corridor_v1 at three demand levels. Relative result on a placeholder fixture, not the real digital twin.*

**Table 11 (V5_learning). v1: deterministic evaluation on fixed seed 999 during training**

| Run | Algorithm | Episodes | Horizon (s) | First eval waiting (s) | Last 5 evals waiting (s) | Training wall time (min) |
|---|---|---|---|---|---|---|
| v1six_ppo_seed0 | IPPO | 300 | 3600 | 33.6 | 29.1 (28.5–29.6) | 45 |
| v1six_ppo_seed1 | IPPO | 300 | 3600 | 34.6 | 29.1 (28.3–29.5) | 44 |
| v1six_ppo_seed2 | IPPO | 300 | 3600 | 31.8 | 29.5 (29.2–29.6) | 44 |
| v1six_dqn_seed0 | DQN | 150 | 1800 | 28.5 | 24.5 (24.2–24.9) | 18 |
| v1six_dqn_seed1 | DQN | 150 | 1800 | 29.6 | 24.9 (24.2–25.4) | 17 |
| v1six_dqn_seed2 | DQN | 150 | 1800 | 29.2 | 25.3 (25.2–25.4) | 17 |

*How to read:* 'First eval' = first evaluation during training; 'last 5' = mean (min–max). IPPO is evaluated on 1-h and DQN on 30-min episodes, so compare only within one algorithm.  
*What it shows:* 6 of 6 runs end with less waiting than at their first evaluation.  
*Source:* `ai/runs/{ppo_ippo,dqn}/osm_corridor_v1/v1six_*` · *CSV:* `tables/V5_learning.csv`

![F16_v1_learning](figures/F16_v1_learning.png)

*Figure 2 (F16_v1_learning). Return and mean waiting on the fixed evaluation seed during training on osm_corridor_v1, 3 seeds each; absolute values differ because IPPO is evaluated on 1-h and DQN on 30-min episodes. Relative result on a placeholder fixture, not the real digital twin.*

**Is IPPO's problem gone?** On the old osm_corridor, IPPO was worse than fixed-time over 1 h and stopped learning at high demand (section 4.5). Both trainings used the same settings, so the network is the only difference. On v1 neither symptom appears. The likely reason is that v1 does not jam: once a network is gridlocked, every action gives a bad reward and the policy cannot learn from it. **The algorithm itself was not improved**; sections 4.7 and 4.8 test it in the saturated morning peaks of v1.

**Table 12 (V3_ippo_v0_vs_v1). IPPO (trained on 1-h episodes) vs fixed-time over 1 h: old and new network**

| Network | Demand | Fixed-time waiting (s) | IPPO waiting (s) | Δ waiting (%) | p (waiting) | Seeds won (waiting) | Teleports, fixed-time | Teleports, IPPO |
|---|---|---|---|---|---|---|---|---|
| osm_corridor (v0) | 0.7 | 58.7 | 46.0 | -21.7* | 0.0020 | 10/10 | 11.0 | 11.3 |
| osm_corridor (v0) | 1.0 | 83.3 | 111.6 | +34.1 | 0.0840 | 3/10 | 30.9 | 66.7 |
| osm_corridor (v0) | 1.5 | 338.5 | 397.5 | +17.4* | 0.0371 | 1/10 | 283.4 | 315.0 |
| osm_corridor_v1 | 0.7 | 40.5 | 25.5 | -37.0* | 0.0020 | 10/10 | 0.0 | 0.0 |
| osm_corridor_v1 | 1.0 | 46.2 | 29.2 | -36.8* | 0.0020 | 10/10 | 0.0 | 0.1 |
| osm_corridor_v1 | 1.5 | 85.4 | 47.1 | -44.8* | 0.0020 | 10/10 | 8.4 | 3.8 |

*How to read:* Mean of 3 IPPO policies over 10 seeds; compare Δ, not the absolute seconds, between the two networks.  
*What it shows:* On the old network IPPO is worse than fixed-time at demand 1.0 (not significant) and 1.5; on v1 it beats fixed-time on every seed.  
*Source:* `ai/runs/eval/osm_corridor/ippo1h_final/results.csv`, `ai/runs/eval/osm_corridor_v1/v1six_final/results.csv` · *CSV:* `tables/V3_ippo_v0_vs_v1.csv`

**Table 13 (V4_ippo_stall). Does IPPO still stop learning at high demand? Training episodes per demand bin**

| Network | Demand bin | Episodes | Share KL < 1e-4 (%) | Median value loss | Mean teleports |
|---|---|---|---|---|---|
| osm_corridor (v0) | < 1.0 | 358 | 5 | 2.48 | 20.7 |
| osm_corridor (v0) | 1.0–1.15 | 261 | 34 | 57.79 | 103.7 |
| osm_corridor (v0) | > 1.15 | 281 | 54 | 285.39 | 201.4 |
| osm_corridor_v1 | < 1.0 | 358 | 0 | 0.06 | 0.0 |
| osm_corridor_v1 | 1.0–1.15 | 261 | 0 | 0.10 | 0.0 |
| osm_corridor_v1 | > 1.15 | 281 | 0 | 0.17 | 0.2 |

*How to read:* 'Share KL < 1e-4' = episodes in which the policy practically did not change; teleports = vehicles removed after being stuck.  
*What it shows:* Above demand 1.15 the policy stopped updating in 54 % of the episodes on the old network and in 0 % on v1; teleports per episode fall from 201 to 0.2.  
*Source:* `ai/runs/ppo_ippo/{osm_corridor/ippo1h,osm_corridor_v1/v1six_ppo}_seed*/episodes.csv` · *CSV:* `tables/V4_ippo_stall.csv`

![F17_ippo_v0_vs_v1](figures/F17_ippo_v0_vs_v1.png)

*Figure 3 (F17_ippo_v0_vs_v1). Each dot is one IPPO training episode (1-h episodes, 3 seeds pooled): PPO update size (left, log scale) and teleports (right) against the demand of the episode. Relative result on a placeholder fixture, not the real digital twin.*

### 4.2 301a smoke run (toy, 20 training episodes)

**Table 14 (B1_301a_smoke). 301a: IPPO after only 20 training episodes vs baselines (toy, demand 1.0, 10 seeds, 30 min)**

| Demand | Controller | Mean waiting (s/veh) | Travel time (s/veh) | Stops (per veh) | CO₂ (g/km) | Completed trips (veh) | Safety violations |
|---|---|---|---|---|---|---|---|
| 1.0 | Fixed-time | 97.8 ± 2.1 | 268.9 ± 4.6 | 3.26 ± 0.07 | 294.9 ± 1.9 | 1163 ± 15 | 0 |
| 1.0 | Webster | **14.9 ± 0.8** | **176.1 ± 3.3** | **1.67 ± 0.11** | **200.1 ± 2.5** | **1251 ± 18** | 0 |
| 1.0 | IPPO smoke | 17.4 ± 0.3 | 179.7 ± 2.2 | 1.86 ± 0.03 | 204.6 ± 0.8 | 1247 ± 18 | 0 |
| 1.0 | SUMO actuated (reference) | 92.3 ± 1.8 | 263.2 ± 4.3 | 3.17 ± 0.05 | 290.3 ± 1.5 | 1160 ± 14 | 276 |

*How to read:* Each row is a controller; values are mean ± 95 % CI over 10 seeds; bold = best value among the safety-compliant controllers (SUMO actuated is a reference only).  
*What it shows:* Even a 20-episode policy cuts waiting from 97.8 s (fixed-time) to 17.4 s, but is still behind Webster (14.9 s). SUMO's actuated programs barely beat fixed-time and break the safety limits in every run.  
*Source:* `ai/runs/eval/toy_corridor/301a_smoke/results.csv` · *CSV:* `tables/B1_301a_smoke.csv`

### 4.3 301b full comparison (both fixtures × demand 0.7 / 1.0 / 1.5)

Training: IPPO 3 seeds × 300 episodes, DQN 1 seed × 150 episodes, all on 30-min episodes. Evaluation: 10 held-out seeds, 30 min after warm-up. 'IPPO' = per-seed mean of the three IPPO policies (single seeds in the appendix). SUMO actuated was only measured in 301a (toy, 1.0) and is not repeated here.

**Table 15 (B2_301b_toy). 301b: all traffic metrics per controller and demand (toy_corridor, 10 seeds, 30 min)**

| Demand | Controller | Mean waiting (s/veh) | Travel time (s/veh) | Time loss (s/veh) | Stops (per veh) | CO₂ (g/km) | Completed trips (veh) | Unfinished (veh) | Teleports (veh) |
|---|---|---|---|---|---|---|---|---|---|
| 0.7 | Fixed-time | 93.1 ± 2.5 | 260.2 ± 5.4 | 126.7 ± 3.4 | 3.00 ± 0.08 | 283.0 ± 1.7 | 827 ± 20 | 153 ± 13 | 0.0 ± 0.0 |
| 0.7 | Webster | 13.5 ± 0.4 | **172.5 ± 2.2** | **34.0 ± 0.8** | **1.58 ± 0.06** | **194.6 ± 1.4** | **882 ± 18** | **98 ± 6** | 0.0 ± 0.0 |
| 0.7 | IPPO (mean of 3 seeds) | 14.6 ± 0.3 | 174.4 ± 2.3 | 35.9 ± 0.5 | 1.67 ± 0.03 | 196.9 ± 0.4 | 879 ± 18 | 101 ± 7 | 0.0 ± 0.0 |
| 0.7 | DQN | **13.4 ± 0.3** | 172.9 ± 2.4 | 34.3 ± 0.7 | 1.65 ± 0.04 | 195.4 ± 1.0 | 881 ± 18 | 99 ± 7 | 0.0 ± 0.0 |
| 1.0 | Fixed-time | 97.8 ± 2.1 | 268.9 ± 4.6 | 136.6 ± 3.2 | 3.26 ± 0.07 | 294.9 ± 1.9 | 1163 ± 15 | 236 ± 6 | 0.0 ± 0.0 |
| 1.0 | Webster | **14.9 ± 0.8** | **176.1 ± 3.3** | **38.2 ± 2.0** | **1.67 ± 0.11** | **200.1 ± 2.5** | **1251 ± 18** | **148 ± 7** | 0.0 ± 0.0 |
| 1.0 | IPPO (mean of 3 seeds) | 16.2 ± 0.4 | 178.8 ± 2.6 | 41.0 ± 1.0 | 1.86 ± 0.05 | 204.0 ± 0.8 | 1249 ± 19 | 151 ± 8 | 0.0 ± 0.0 |
| 1.0 | DQN | 15.4 ± 0.4 | 177.4 ± 2.3 | 39.5 ± 0.8 | 1.80 ± 0.05 | 202.1 ± 0.6 | 1248 ± 18 | 152 ± 6 | 0.0 ± 0.0 |
| 1.5 | Fixed-time | 127.5 ± 8.9 | 314.8 ± 13.2 | 187.0 ± 13.8 | 4.51 ± 0.38 | 347.9 ± 13.8 | 1665 ± 19 | 442 ± 31 | 0.0 ± 0.0 |
| 1.5 | Webster | 24.9 ± 1.2 | **192.7 ± 2.7** | **56.0 ± 2.2** | **2.22 ± 0.10** | **219.4 ± 2.3** | **1859 ± 32** | **248 ± 18** | 0.0 ± 0.0 |
| 1.5 | IPPO (mean of 3 seeds) | 25.0 ± 1.8 | 197.9 ± 4.5 | 61.6 ± 3.8 | 2.76 ± 0.19 | 228.9 ± 3.8 | 1851 ± 27 | 256 ± 19 | 0.0 ± 0.0 |
| 1.5 | DQN | **23.3 ± 1.3** | 193.9 ± 3.3 | 57.4 ± 2.7 | 2.53 ± 0.12 | 223.5 ± 2.7 | 1857 ± 27 | 250 ± 20 | 0.0 ± 0.0 |

*How to read:* Rows grouped by demand; mean ± 95 % CI over 10 seeds; bold = best value within each demand level.  
*What it shows:* On toy every controller beats the untuned fixed-time plan by 80–86 % in waiting. Against Webster the learned policies are close: at demand 1.0 Webster 14.9 s, IPPO 16.2 s, DQN 15.4 s.  
*Source:* `ai/runs/eval/toy_corridor/301b_final/results.csv` · *CSV:* `tables/B2_301b_toy.csv`

**Table 16 (B2_301b_osm). 301b: all traffic metrics per controller and demand (osm_corridor, 10 seeds, 30 min)**

| Demand | Controller | Mean waiting (s/veh) | Travel time (s/veh) | Time loss (s/veh) | Stops (per veh) | CO₂ (g/km) | Completed trips (veh) | Unfinished (veh) | Teleports (veh) |
|---|---|---|---|---|---|---|---|---|---|
| 0.7 | Fixed-time | 44.6 ± 2.3 | 187.6 ± 4.2 | 86.3 ± 3.3 | **2.06 ± 0.07** | 324.4 ± 2.7 | 1247 ± 21 | 162 ± 11 | 2.2 ± 1.0 |
| 0.7 | Webster | 41.2 ± 3.0 | 185.9 ± 4.8 | 84.2 ± 3.9 | 2.38 ± 0.09 | 325.4 ± 2.9 | 1248 ± 22 | 160 ± 11 | 2.5 ± 1.6 |
| 0.7 | IPPO (mean of 3 seeds) | **34.5 ± 2.4** | 177.7 ± 4.4 | 76.1 ± 3.5 | 2.18 ± 0.10 | 318.9 ± 2.8 | 1254 ± 21 | **154 ± 9** | **2.0 ± 0.8** |
| 0.7 | DQN | 34.5 ± 1.8 | **177.3 ± 3.5** | **75.7 ± 2.6** | 2.14 ± 0.07 | **317.4 ± 2.2** | **1254 ± 23** | 154 ± 11 | 2.2 ± 1.3 |
| 1.0 | Fixed-time | 52.2 ± 2.2 | 200.0 ± 3.3 | 98.8 ± 2.9 | **2.45 ± 0.07** | 335.2 ± 2.4 | 1750 ± 16 | 264 ± 8 | **4.0 ± 1.7** |
| 1.0 | Webster | 58.0 ± 4.0 | 207.4 ± 4.6 | 107.0 ± 4.5 | 2.86 ± 0.10 | 344.9 ± 3.9 | 1733 ± 22 | 279 ± 16 | 5.1 ± 1.9 |
| 1.0 | IPPO (mean of 3 seeds) | 50.6 ± 3.6 | 198.0 ± 3.6 | 98.1 ± 3.5 | 2.83 ± 0.09 | 339.0 ± 2.9 | 1744 ± 20 | 270 ± 15 | 6.3 ± 2.5 |
| 1.0 | DQN | **44.1 ± 2.3** | **193.2 ± 4.2** | **91.9 ± 3.5** | 2.73 ± 0.09 | **332.4 ± 2.9** | **1766 ± 17** | **248 ± 11** | 4.1 ± 1.6 |
| 1.5 | Fixed-time | **155.3 ± 27.6** | **299.0 ± 25.1** | **208.7 ± 27.0** | **3.51 ± 0.15** | **449.5 ± 29.4** | **2117 ± 96** | **806 ± 71** | **65.9 ± 23.9** |
| 1.5 | Webster | 181.1 ± 12.9 | 326.4 ± 11.3 | 238.6 ± 12.3 | 4.27 ± 0.15 | 482.5 ± 15.1 | 2018 ± 64 | 892 ± 56 | 76.0 ± 9.0 |
| 1.5 | IPPO (mean of 3 seeds) | 170.3 ± 11.4 | 321.1 ± 10.9 | 232.4 ± 11.5 | 4.59 ± 0.14 | 474.9 ± 12.7 | 2069 ± 49 | 893 ± 30 | 72.7 ± 11.8 |
| 1.5 | DQN | 170.2 ± 13.9 | 319.3 ± 13.4 | 230.2 ± 13.9 | 4.37 ± 0.16 | 472.5 ± 15.3 | 2066 ± 63 | 891 ± 41 | 75.9 ± 11.9 |

*How to read:* Rows grouped by demand; mean ± 95 % CI over 10 seeds; bold = best value within each demand level.  
*What it shows:* On OSM the learned policies are best at light and normal demand (DQN 44.1 s vs fixed-time 52.2 s at 1.0). At peak (1.5) the network is oversaturated for every controller (hundreds of unfinished vehicles) and no learned controller beats fixed-time.  
*Source:* `ai/runs/eval/osm_corridor/301b_final/results.csv` · *CSV:* `tables/B2_301b_osm.csv`

![F01_301b_waiting](figures/F01_301b_waiting.png)

*Figure 4 (F01_301b_waiting). Mean waiting time per vehicle ± 95 % CI, per fixture (toy_corridor, osm_corridor) and demand scale. † OSM at 1.5 is oversaturated for every controller. Relative result on a placeholder fixture, not the real digital twin.*

**Table 17 (B3_301b_significance). 301b: learned controllers vs fixed-time and vs Webster (paired over 10 seeds)**

| Fixture | Demand | Controller | vs | Δ waiting (%) | p (waiting) | Seeds won (waiting) | Δ travel (%) | p (travel) | Seeds won (travel) |
|---|---|---|---|---|---|---|---|---|---|
| toy | 0.7 | Webster | Fixed-time | -85.5* | 0.0020 | 10/10 | -33.7* | 0.0020 | 10/10 |
| toy | 0.7 | IPPO (mean of 3 seeds) | Fixed-time | -84.3* | 0.0020 | 10/10 | -33.0* | 0.0020 | 10/10 |
| toy | 0.7 | DQN | Fixed-time | -85.6* | 0.0020 | 10/10 | -33.6* | 0.0020 | 10/10 |
| toy | 0.7 | IPPO (mean of 3 seeds) | Webster | +8.5* | 0.0020 | 0/10 | +1.1* | 0.0039 | 1/10 |
| toy | 0.7 | DQN | Webster | -0.3 | 0.9219 | 4/10 | +0.2 | 0.1602 | 3/10 |
| toy | 1.0 | Webster | Fixed-time | -84.8* | 0.0020 | 10/10 | -34.5* | 0.0020 | 10/10 |
| toy | 1.0 | IPPO (mean of 3 seeds) | Fixed-time | -83.4* | 0.0020 | 10/10 | -33.5* | 0.0020 | 10/10 |
| toy | 1.0 | DQN | Fixed-time | -84.3* | 0.0020 | 10/10 | -34.0* | 0.0020 | 10/10 |
| toy | 1.0 | IPPO (mean of 3 seeds) | Webster | +8.8* | 0.0020 | 0/10 | +1.6* | 0.0020 | 0/10 |
| toy | 1.0 | DQN | Webster | +3.1 | 0.2324 | 4/10 | +0.8* | 0.0488 | 1/10 |
| toy | 1.5 | Webster | Fixed-time | -80.5* | 0.0020 | 10/10 | -38.8* | 0.0020 | 10/10 |
| toy | 1.5 | IPPO (mean of 3 seeds) | Fixed-time | -80.4* | 0.0020 | 10/10 | -37.1* | 0.0020 | 10/10 |
| toy | 1.5 | DQN | Fixed-time | -81.7* | 0.0020 | 10/10 | -38.4* | 0.0020 | 10/10 |
| toy | 1.5 | IPPO (mean of 3 seeds) | Webster | +0.7 | 0.6953 | 4/10 | +2.7* | 0.0020 | 0/10 |
| toy | 1.5 | DQN | Webster | -6.1* | 0.0020 | 10/10 | +0.6 | 0.0840 | 2/10 |
| OSM | 0.7 | Webster | Fixed-time | -7.7* | 0.0098 | 8/10 | -0.9 | 0.3223 | 8/10 |
| OSM | 0.7 | IPPO (mean of 3 seeds) | Fixed-time | -22.8* | 0.0020 | 10/10 | -5.3* | 0.0020 | 10/10 |
| OSM | 0.7 | DQN | Fixed-time | -22.8* | 0.0020 | 10/10 | -5.5* | 0.0020 | 10/10 |
| OSM | 0.7 | IPPO (mean of 3 seeds) | Webster | -16.3* | 0.0020 | 10/10 | -4.4* | 0.0020 | 10/10 |
| OSM | 0.7 | DQN | Webster | -16.3* | 0.0020 | 10/10 | -4.6* | 0.0020 | 10/10 |
| OSM | 1.0 | Webster | Fixed-time | +11.1* | 0.0039 | 1/10 | +3.7* | 0.0020 | 0/10 |
| OSM | 1.0 | IPPO (mean of 3 seeds) | Fixed-time | -3.0 | 0.3223 | 7/10 | -1.0 | 0.1055 | 7/10 |
| OSM | 1.0 | DQN | Fixed-time | -15.4* | 0.0020 | 10/10 | -3.4* | 0.0020 | 10/10 |
| OSM | 1.0 | IPPO (mean of 3 seeds) | Webster | -12.7* | 0.0020 | 10/10 | -4.6* | 0.0020 | 10/10 |
| OSM | 1.0 | DQN | Webster | -23.9* | 0.0020 | 10/10 | -6.9* | 0.0020 | 10/10 |
| OSM | 1.5 | Webster | Fixed-time | +16.6* | 0.0371 | 2/10 | +9.2* | 0.0195 | 2/10 |
| OSM | 1.5 | IPPO (mean of 3 seeds) | Fixed-time | +9.7 | 0.3223 | 4/10 | +7.4* | 0.0488 | 3/10 |
| OSM | 1.5 | DQN | Fixed-time | +9.6 | 0.1934 | 4/10 | +6.8 | 0.0645 | 2/10 |
| OSM | 1.5 | IPPO (mean of 3 seeds) | Webster | -6.0 | 0.1602 | 8/10 | -1.6 | 0.3750 | 6/10 |
| OSM | 1.5 | DQN | Webster | -6.0 | 0.1309 | 6/10 | -2.2 | 0.1602 | 7/10 |

*How to read:* Δ = change of the mean (negative = better); * = Wilcoxon p < 0.05; 'seeds won' = seeds where the controller was lower.  
*What it shows:* Versus fixed-time the learned controllers win 10/10 seeds everywhere except OSM 1.0 (IPPO not significant) and OSM 1.5 (all worse). Versus Webster they lose slightly on toy (IPPO +8–9 %) and win clearly on OSM at 0.7 and 1.0.  
*Source:* `ai/runs/eval/*/301b_final/results.csv` · *CSV:* `tables/B3_301b_significance.csv`

![F02_301b_heatmap](figures/F02_301b_heatmap.png)

*Figure 5 (F02_301b_heatmap). Change of mean waiting (%) vs fixed-time (left) and vs Webster (right) per controller, fixture (toy_corridor, osm_corridor) and demand; * = significant. Relative result on a placeholder fixture, not the real digital twin.*

### 4.4 Learning curves (every training run)

**Table 18 (B4_learning_summary). Every training run: deterministic evaluation on fixed seed 999 at the start and at the end of training**

| Fixture | Run | Algorithm | Episodes | Horizon (s) | First eval waiting (s) | Last 5 evals waiting (s) | First eval return | Last 5 evals return | Training wall time (min) |
|---|---|---|---|---|---|---|---|---|---|
| OSM | 302_osm_smoke_seed0 | IPPO | 40 | 1800 | 56.9 | 46.3 (45.5–47.4) | -76.8 | -67.2 | 4 |
| OSM | 301b_ippo_seed0 | IPPO | 300 | 1800 | 56.9 | 45.6 (43.3–47.9) | -76.8 | -36.4 | 60 |
| OSM | 301b_ippo_seed1 | IPPO | 300 | 1800 | 63.1 | 45.4 (43.4–47.3) | -97.0 | -35.4 | 59 |
| OSM | 301b_ippo_seed2 | IPPO | 300 | 1800 | 51.0 | 45.4 (44.3–47.2) | -72.6 | -35.4 | 59 |
| OSM | 301b_dqn_seed0 | DQN | 150 | 1800 | 48.1 | 45.0 (42.1–51.4) | -50.5 | -35.9 | 29 |
| OSM | ippo1h_seed0 | IPPO | 300 | 3600 | 84.3 | 65.8 (56.1–84.6) | -184.4 | -106.2 | 43 |
| OSM | ippo1h_seed1 | IPPO | 300 | 3600 | 64.8 | 60.6 (53.9–71.0) | -203.8 | -88.5 | 41 |
| OSM | ippo1h_seed2 | IPPO | 300 | 3600 | 96.2 | 61.0 (53.8–72.4) | -241.6 | -92.9 | 41 |
| toy | 301a_smoke_seed0 | IPPO | 20 | 1800 | 24.0 | 20.9 (17.3–25.2) | -56.6 | -41.4 | 1 |
| toy | 301b_ippo_seed0 | IPPO | 300 | 1800 | 24.0 | 16.8 (15.0–17.7) | -56.6 | -22.8 | 15 |
| toy | 301b_ippo_seed1 | IPPO | 300 | 1800 | 24.0 | 15.8 (14.8–16.4) | -56.6 | -21.3 | 15 |
| toy | 301b_ippo_seed2 | IPPO | 300 | 1800 | 24.0 | 16.2 (15.1–17.8) | -56.6 | -21.9 | 15 |
| toy | 301b_dqn_seed0 | DQN | 150 | 1800 | 16.4 | 15.2 (14.7–15.8) | -25.6 | -21.5 | 15 |
| toy | ippo1h_seed0 | IPPO | 300 | 3600 | 25.9 | 16.3 (16.0–16.5) | -120.9 | -44.5 | 9 |
| toy | ippo1h_seed1 | IPPO | 300 | 3600 | 24.5 | 16.0 (15.6–16.2) | -104.3 | -42.8 | 9 |
| toy | ippo1h_seed2 | IPPO | 300 | 3600 | 24.7 | 16.1 (15.4–16.6) | -103.2 | -43.4 | 9 |

*How to read:* 'First eval' = first evaluation during training; 'last 5' = mean (min–max) of the last five evaluations. 1-h runs are evaluated on 1-h episodes, so their absolute values are not comparable with 30-min runs.  
*What it shows:* Every run ends better than its first evaluation. The 30-min runs flatten (last-5 spread within a few seconds); the OSM 1-h runs stay noisy (last-5 range up to 30 s), a sign of the unstable learning under high demand shown in Table B8.  
*Source:* `ai/runs/{ppo_ippo,dqn}/<fixture>/<run>/ (TensorBoard events, episodes.csv)` · *CSV:* `tables/B4_learning_summary.csv`

![F03_learning_toy_30min](figures/F03_learning_toy_30min.png)

*Figure 6 (F03_learning_toy_30min). Return and mean waiting on the fixed evaluation seed during training, toy_corridor (30-min episodes): smoke run, IPPO (3 seeds, band = min–max) and DQN. Relative result on a placeholder fixture, not the real digital twin.*

![F04_learning_osm_30min](figures/F04_learning_osm_30min.png)

*Figure 7 (F04_learning_osm_30min). Return and mean waiting on the fixed evaluation seed during training, osm_corridor (30-min episodes): smoke run, IPPO (3 seeds, band = min–max) and DQN. Relative result on a placeholder fixture, not the real digital twin.*

![F05_learning_ippo1h](figures/F05_learning_ippo1h.png)

*Figure 8 (F05_learning_ippo1h). Return and mean waiting on the fixed evaluation seed (1-h evaluation episodes) during the IPPO 1-h retraining, toy_corridor and osm_corridor, 3 seeds each. Relative result on a placeholder fixture, not the real digital twin.*

### 4.5 1-hour horizon: 30-min-trained vs 1-h-trained IPPO

**Table 19 (B5_horizon3600_diagnostic). Diagnostic that triggered the retraining: 301b policies run for 1 h instead of 30 min (OSM, demand 1.0, no EVs)**

| Demand | Controller | Mean waiting (s/veh) | Travel time (s/veh) | Completed trips (veh) | Unfinished (veh) | Teleports (veh) |
|---|---|---|---|---|---|---|
| 1.0 | Fixed-time | 83.3 ± 37.1 | 241.9 ± 36.1 | 3602 ± 114 | 186 ± 113 | 30.9 ± 32.7 |
| 1.0 | IPPO seed 0 | 117.0 ± 55.3 | 272.9 ± 53.4 | 3472 ± 167 | 309 ± 163 | 69.2 ± 47.2 |
| 1.0 | IPPO seed 1 | 107.5 ± 54.1 | 264.0 ± 51.8 | 3490 ± 168 | 291 ± 158 | 61.3 ± 41.9 |
| 1.0 | IPPO seed 2 | 127.4 ± 57.2 | 281.9 ± 55.1 | 3411 ± 181 | 368 ± 183 | 81.5 ± 52.5 |
| 1.0 | DQN | **62.6 ± 31.4** | **222.1 ± 30.8** | **3648 ± 102** | **141 ± 102** | **21.6 ± 22.8** |

*How to read:* Same seeds 1000–1009 as 301b, horizon 3600 s; mean ± 95 % CI; bold = best.  
*What it shows:* Over 1 h all three 30-min-trained IPPO policies are worse than fixed-time (waiting 108–127 s vs 83 s) and leave more vehicles unfinished; DQN stays better (63 s).  
*Source:* `ai/runs/eval/osm_corridor/301b_horizon3600/*/results.csv` · *CSV:* `tables/B5_horizon3600_diagnostic.csv`

**Retraining.** IPPO was retrained from scratch on 1-h episodes (3 seeds × 300 episodes per fixture, 3600 s horizon, otherwise the 301b settings) and evaluated together with the 301b policies over 1 h on the same 10 seeds and 3 demand levels.

**Table 20 (B6_ippo1h_metrics). 1-h evaluation: 30-min-trained vs 1-h-trained IPPO, with baselines and DQN (both fixtures, 10 seeds, 3600 s)**

| Fixture | Demand | Controller | Mean waiting (s/veh) | Travel time (s/veh) | CO₂ (g/km) | Completed trips (veh) | Unfinished (veh) | Teleports (veh) |
|---|---|---|---|---|---|---|---|---|
| toy | 0.7 | Fixed-time | 97.6 ± 1.6 | 272.3 ± 3.1 | 284.4 ± 1.3 | 1805 ± 37 | 161 ± 10 | 0.0 ± 0.0 |
| toy | 0.7 | Webster | 14.0 ± 0.5 | 176.9 ± 1.9 | 195.0 ± 1.7 | 1858 ± 33 | 107 ± 6 | 0.0 ± 0.0 |
| toy | 0.7 | IPPO 30-min-trained (mean) | 14.9 ± 0.2 | 178.4 ± 1.5 | 196.9 ± 0.4 | 1858 ± 34 | 107 ± 5 | 0.0 ± 0.0 |
| toy | 0.7 | IPPO 1-h-trained (mean) | 14.2 ± 0.3 | **176.7 ± 1.6** | **193.9 ± 0.7** | **1859 ± 34** | **106 ± 5** | 0.0 ± 0.0 |
| toy | 0.7 | DQN | **13.6 ± 0.2** | 176.8 ± 1.5 | 195.3 ± 0.6 | 1859 ± 35 | 106 ± 5 | 0.0 ± 0.0 |
| toy | 1.0 | Fixed-time | 105.2 ± 1.1 | 286.7 ± 1.6 | 297.5 ± 1.4 | 2550 ± 43 | 241 ± 12 | 0.0 ± 0.0 |
| toy | 1.0 | Webster | **15.4 ± 0.5** | **182.6 ± 1.3** | **200.5 ± 1.9** | **2641 ± 43** | **150 ± 5** | 0.0 ± 0.0 |
| toy | 1.0 | IPPO 30-min-trained (mean) | 16.7 ± 0.4 | 185.1 ± 1.0 | 204.0 ± 0.9 | 2640 ± 44 | 151 ± 4 | 0.0 ± 0.0 |
| toy | 1.0 | IPPO 1-h-trained (mean) | 16.2 ± 0.2 | 184.0 ± 0.8 | 202.3 ± 0.6 | 2640 ± 44 | 151 ± 3 | 0.0 ± 0.0 |
| toy | 1.0 | DQN | 16.2 ± 0.3 | 184.2 ± 0.9 | 203.0 ± 0.6 | 2638 ± 43 | 154 ± 4 | 0.0 ± 0.0 |
| toy | 1.5 | Fixed-time | 150.1 ± 11.1 | 357.1 ± 16.9 | 365.8 ± 14.9 | 3709 ± 20 | 478 ± 34 | 0.0 ± 0.0 |
| toy | 1.5 | Webster | 24.9 ± 1.2 | **199.3 ± 1.9** | **219.1 ± 1.5** | **3951 ± 30** | **236 ± 11** | 0.0 ± 0.0 |
| toy | 1.5 | IPPO 30-min-trained (mean) | 25.2 ± 0.8 | 204.2 ± 2.0 | 227.3 ± 1.5 | 3942 ± 26 | 245 ± 12 | 0.0 ± 0.0 |
| toy | 1.5 | IPPO 1-h-trained (mean) | 26.5 ± 0.6 | 206.9 ± 1.9 | 229.6 ± 1.1 | 3940 ± 30 | 247 ± 12 | 0.0 ± 0.0 |
| toy | 1.5 | DQN | **24.0 ± 0.6** | 201.2 ± 1.4 | 223.1 ± 1.0 | 3946 ± 31 | 241 ± 10 | 0.0 ± 0.0 |
| OSM | 0.7 | Fixed-time | 58.7 ± 17.4 | 211.5 ± 17.0 | 335.4 ± 15.1 | 2571 ± 41 | 84 ± 40 | 11.0 ± 10.9 |
| OSM | 0.7 | Webster | 52.1 ± 19.9 | 206.1 ± 19.1 | 334.1 ± 17.3 | 2573 ± 47 | 82 ± 47 | 11.7 ± 14.0 |
| OSM | 0.7 | IPPO 30-min-trained (mean) | 44.8 ± 15.9 | 197.2 ± 15.5 | 327.3 ± 13.7 | 2581 ± 41 | 74 ± 41 | 10.4 ± 9.8 |
| OSM | 0.7 | IPPO 1-h-trained (mean) | 46.0 ± 17.3 | 198.3 ± 16.9 | 328.0 ± 14.9 | 2582 ± 41 | 74 ± 41 | 11.3 ± 9.7 |
| OSM | 0.7 | DQN | **44.2 ± 16.0** | **196.2 ± 15.5** | **325.3 ± 13.7** | **2582 ± 43** | **73 ± 42** | **10.2 ± 9.7** |
| OSM | 1.0 | Fixed-time | 83.3 ± 37.1 | 241.9 ± 36.1 | 360.7 ± 34.0 | 3602 ± 114 | 186 ± 113 | 30.9 ± 32.7 |
| OSM | 1.0 | Webster | 103.7 ± 45.2 | 263.9 ± 43.4 | 383.1 ± 42.4 | 3520 ± 162 | 265 ± 156 | 46.5 ± 37.9 |
| OSM | 1.0 | IPPO 30-min-trained (mean) | 117.3 ± 52.4 | 272.9 ± 50.6 | 396.6 ± 49.9 | 3458 ± 159 | 322 ± 155 | 70.7 ± 43.7 |
| OSM | 1.0 | IPPO 1-h-trained (mean) | 111.6 ± 48.0 | 267.2 ± 45.4 | 390.7 ± 45.0 | 3481 ± 149 | 301 ± 149 | 66.7 ± 44.7 |
| OSM | 1.0 | DQN | **62.6 ± 31.4** | **222.1 ± 30.8** | **346.8 ± 28.6** | **3648 ± 102** | **141 ± 102** | **21.6 ± 22.8** |
| OSM | 1.5 | Fixed-time | **338.5 ± 59.4** | **508.2 ± 59.5** | **612.2 ± 63.4** | **4241 ± 249** | **1078 ± 203** | **283.4 ± 68.3** |
| OSM | 1.5 | Webster | 402.3 ± 50.4 | 576.4 ± 47.1 | 681.4 ± 63.7 | 4028 ± 215 | 1204 ± 195 | 348.9 ± 71.9 |
| OSM | 1.5 | IPPO 30-min-trained (mean) | 377.8 ± 30.2 | 561.3 ± 30.3 | 653.2 ± 33.3 | 4145 ± 116 | 1123 ± 94 | 307.7 ± 36.0 |
| OSM | 1.5 | IPPO 1-h-trained (mean) | 397.5 ± 32.7 | 579.1 ± 34.2 | 675.7 ± 34.9 | 4052 ± 101 | 1196 ± 89 | 315.0 ± 41.2 |
| OSM | 1.5 | DQN | 378.5 ± 49.8 | 556.2 ± 47.6 | 660.4 ± 61.7 | 4140 ± 193 | 1166 ± 189 | 336.5 ± 78.0 |

*How to read:* Rows grouped by fixture and demand; IPPO rows are the per-seed mean of 3 policies; mean ± 95 % CI; bold = best within each group.  
*What it shows:* Retraining on 1-h episodes did not fix the problem on OSM at normal demand: the 1-h-trained IPPO waits 112 s vs 117 s for the 30-min-trained one and 83 s for fixed-time; DQN (63 s) remains the best controller over 1 h.  
*Source:* `ai/runs/eval/*/ippo1h_final/results.csv` · *CSV:* `tables/B6_ippo1h_metrics.csv`

**Table 21 (B7_ippo1h_significance). 1-h evaluation: paired comparisons (10 seeds)**

| Fixture | Demand | Controller | vs | Δ waiting (%) | p (waiting) | Seeds won (waiting) | Δ travel (%) | p (travel) | Seeds won (travel) |
|---|---|---|---|---|---|---|---|---|---|
| toy | 0.7 | IPPO 1-h-trained (mean) | Fixed-time | -85.5* | 0.0020 | 10/10 | -35.1* | 0.0020 | 10/10 |
| toy | 0.7 | IPPO 30-min-trained (mean) | Fixed-time | -84.7* | 0.0020 | 10/10 | -34.5* | 0.0020 | 10/10 |
| toy | 0.7 | DQN | Fixed-time | -86.0* | 0.0020 | 10/10 | -35.1* | 0.0020 | 10/10 |
| toy | 0.7 | IPPO 1-h-trained (mean) | Webster | +1.4 | 0.3750 | 4/10 | -0.1 | 0.6250 | 6/10 |
| toy | 0.7 | IPPO 30-min-trained (mean) | Webster | +6.8* | 0.0020 | 0/10 | +0.8* | 0.0137 | 2/10 |
| toy | 0.7 | DQN | Webster | -2.5 | 0.0645 | 7/10 | -0.1 | 0.9219 | 5/10 |
| toy | 0.7 | IPPO 1-h-trained (mean) | IPPO 30-min-trained (mean) | -5.1* | 0.0020 | 10/10 | -1.0* | 0.0020 | 10/10 |
| toy | 1.0 | IPPO 1-h-trained (mean) | Fixed-time | -84.6* | 0.0020 | 10/10 | -35.8* | 0.0020 | 10/10 |
| toy | 1.0 | IPPO 30-min-trained (mean) | Fixed-time | -84.1* | 0.0020 | 10/10 | -35.4* | 0.0020 | 10/10 |
| toy | 1.0 | DQN | Fixed-time | -84.6* | 0.0020 | 10/10 | -35.7* | 0.0020 | 10/10 |
| toy | 1.0 | IPPO 1-h-trained (mean) | Webster | +4.9* | 0.0039 | 1/10 | +0.8* | 0.0137 | 1/10 |
| toy | 1.0 | IPPO 30-min-trained (mean) | Webster | +8.4* | 0.0020 | 0/10 | +1.4* | 0.0039 | 1/10 |
| toy | 1.0 | DQN | Webster | +4.6* | 0.0195 | 1/10 | +0.9* | 0.0273 | 1/10 |
| toy | 1.0 | IPPO 1-h-trained (mean) | IPPO 30-min-trained (mean) | -3.2* | 0.0020 | 10/10 | -0.6* | 0.0020 | 10/10 |
| toy | 1.5 | IPPO 1-h-trained (mean) | Fixed-time | -82.3* | 0.0020 | 10/10 | -42.0* | 0.0020 | 10/10 |
| toy | 1.5 | IPPO 30-min-trained (mean) | Fixed-time | -83.2* | 0.0020 | 10/10 | -42.8* | 0.0020 | 10/10 |
| toy | 1.5 | DQN | Fixed-time | -84.0* | 0.0020 | 10/10 | -43.7* | 0.0020 | 10/10 |
| toy | 1.5 | IPPO 1-h-trained (mean) | Webster | +6.6* | 0.0273 | 2/10 | +3.8* | 0.0020 | 0/10 |
| toy | 1.5 | IPPO 30-min-trained (mean) | Webster | +1.1 | 0.6953 | 5/10 | +2.5* | 0.0020 | 0/10 |
| toy | 1.5 | DQN | Webster | -3.7 | 0.1602 | 7/10 | +1.0* | 0.0098 | 1/10 |
| toy | 1.5 | IPPO 1-h-trained (mean) | IPPO 30-min-trained (mean) | +5.5* | 0.0020 | 0/10 | +1.3* | 0.0020 | 0/10 |
| OSM | 0.7 | IPPO 1-h-trained (mean) | Fixed-time | -21.7* | 0.0020 | 10/10 | -6.2* | 0.0020 | 10/10 |
| OSM | 0.7 | IPPO 30-min-trained (mean) | Fixed-time | -23.6* | 0.0020 | 10/10 | -6.7* | 0.0020 | 10/10 |
| OSM | 0.7 | DQN | Fixed-time | -24.6* | 0.0020 | 10/10 | -7.2* | 0.0020 | 10/10 |
| OSM | 0.7 | IPPO 1-h-trained (mean) | Webster | -11.7* | 0.0020 | 10/10 | -3.8* | 0.0020 | 10/10 |
| OSM | 0.7 | IPPO 30-min-trained (mean) | Webster | -13.9* | 0.0020 | 10/10 | -4.3* | 0.0020 | 10/10 |
| OSM | 0.7 | DQN | Webster | -15.0* | 0.0020 | 10/10 | -4.8* | 0.0020 | 10/10 |
| OSM | 0.7 | IPPO 1-h-trained (mean) | IPPO 30-min-trained (mean) | +2.5 | 0.1309 | 3/10 | +0.6 | 0.1309 | 3/10 |
| OSM | 1.0 | IPPO 1-h-trained (mean) | Fixed-time | +34.1 | 0.0840 | 3/10 | +10.5 | 0.1055 | 4/10 |
| OSM | 1.0 | IPPO 30-min-trained (mean) | Fixed-time | +40.9* | 0.0137 | 2/10 | +12.8* | 0.0137 | 2/10 |
| OSM | 1.0 | DQN | Fixed-time | -24.8* | 0.0020 | 10/10 | -8.2* | 0.0020 | 10/10 |
| OSM | 1.0 | IPPO 1-h-trained (mean) | Webster | +7.7 | 0.5566 | 4/10 | +1.3 | 1.0000 | 5/10 |
| OSM | 1.0 | IPPO 30-min-trained (mean) | Webster | +13.2 | 0.2754 | 4/10 | +3.4 | 0.6250 | 4/10 |
| OSM | 1.0 | DQN | Webster | -39.6* | 0.0020 | 10/10 | -15.8* | 0.0020 | 10/10 |
| OSM | 1.0 | IPPO 1-h-trained (mean) | IPPO 30-min-trained (mean) | -4.8 | 0.5566 | 6/10 | -2.1 | 0.4922 | 6/10 |
| OSM | 1.5 | IPPO 1-h-trained (mean) | Fixed-time | +17.4* | 0.0371 | 1/10 | +13.9* | 0.0137 | 1/10 |
| OSM | 1.5 | IPPO 30-min-trained (mean) | Fixed-time | +11.6 | 0.0840 | 2/10 | +10.4 | 0.0645 | 1/10 |
| OSM | 1.5 | DQN | Fixed-time | +11.8 | 0.1055 | 2/10 | +9.4 | 0.0840 | 2/10 |
| OSM | 1.5 | IPPO 1-h-trained (mean) | Webster | -1.2 | 0.7695 | 3/10 | +0.5 | 0.7695 | 3/10 |
| OSM | 1.5 | IPPO 30-min-trained (mean) | Webster | -6.1 | 0.4316 | 7/10 | -2.6 | 1.0000 | 4/10 |
| OSM | 1.5 | DQN | Webster | -5.9 | 0.4922 | 6/10 | -3.5 | 0.4922 | 6/10 |
| OSM | 1.5 | IPPO 1-h-trained (mean) | IPPO 30-min-trained (mean) | +5.2* | 0.0039 | 1/10 | +3.2* | 0.0098 | 2/10 |

*How to read:* Δ = change of the mean (negative = better); * = p < 0.05; the 'vs IPPO 30-min-trained' rows answer whether retraining helped.  
*What it shows:* On toy the 1-h retraining helps a little at light and normal demand (−3 to −5 %, 10/10 seeds) but is worse at peak; on OSM it is not significantly better than the 30-min policy at 0.7 and 1.0 and is worse at 1.5.  
*Source:* `ai/runs/eval/*/ippo1h_final/results.csv` · *CSV:* `tables/B7_ippo1h_significance.csv`

![F06_ippo1h_waiting](figures/F06_ippo1h_waiting.png)

*Figure 9 (F06_ippo1h_waiting). Mean waiting time per vehicle ± 95 % CI over 1 h (3600 s), toy_corridor and osm_corridor, 10 seeds. Relative result on a placeholder fixture, not the real digital twin.*

**Table 22 (B8_kl_by_demand). Why IPPO stops learning under high demand: PPO update size, value error and gridlock per training-demand bin**

| Fixture | Training | Demand bin | Episodes | Share KL < 1e-4 (%) | Median value loss | Mean teleports |
|---|---|---|---|---|---|---|
| toy | 30-min-trained (301b) | < 1.0 | 358 | 0 | 0.05 | 0.0 |
| toy | 30-min-trained (301b) | 1.0–1.15 | 261 | 0 | 0.07 | 0.0 |
| toy | 30-min-trained (301b) | > 1.15 | 281 | 0 | 0.14 | 0.0 |
| toy | 1-h-trained | < 1.0 | 358 | 0 | 0.05 | 0.0 |
| toy | 1-h-trained | 1.0–1.15 | 261 | 0 | 0.07 | 0.0 |
| toy | 1-h-trained | > 1.15 | 281 | 0 | 0.13 | 0.0 |
| OSM | 30-min-trained (301b) | < 1.0 | 358 | 2 | 1.38 | 4.8 |
| OSM | 30-min-trained (301b) | 1.0–1.15 | 261 | 10 | 3.49 | 12.0 |
| OSM | 30-min-trained (301b) | > 1.15 | 281 | 24 | 30.59 | 31.3 |
| OSM | 1-h-trained | < 1.0 | 358 | 5 | 2.48 | 20.7 |
| OSM | 1-h-trained | 1.0–1.15 | 261 | 34 | 57.79 | 103.7 |
| OSM | 1-h-trained | > 1.15 | 281 | 54 | 285.39 | 201.4 |

*How to read:* 'Share KL < 1e-4' = training episodes in which the policy practically did not change; high value loss = the critic cannot predict returns; teleports = vehicles removed after being stuck.  
*What it shows:* On OSM above demand 1.15 the 1-h-trained policy barely updates in 54 % of episodes (vs 5 % below 1.0), while value loss and teleports explode: once the network jams, the reward signal stops telling the policy what to do. Longer episodes make this worse, not better.  
*Source:* `ai/runs/ppo_ippo/*/{301b_ippo,ippo1h}_seed*/episodes.csv` · *CSV:* `tables/B8_kl_by_demand.csv`

![F07_kl_vs_demand](figures/F07_kl_vs_demand.png)

*Figure 10 (F07_kl_vs_demand). Each dot is one IPPO training episode on osm_corridor (3 seeds pooled): approximate KL of the PPO update (left, log scale) and teleports (right) against the episode's demand scale. Relative result on a placeholder fixture, not the real digital twin.*

### 4.6 Webster saturation-flow sweep (1500–1900 veh/h/lane)

**Table 23 (B9_webster_sweep). Webster mean waiting at five saturation-flow values (10 seeds, 30 min)**

| Fixture | Demand | Saturation flow (veh/h/lane) | Mean waiting (s/veh) | Δ vs fixed-time (%) | Mean cycle (s) |
|---|---|---|---|---|---|
| toy | 1.0 | 1500 | **13.9 ± 1.1** | **-85.8** | 34 |
| toy | 1.0 | 1600 | 14.8 ± 0.9 | -84.9 | 32 |
| toy | 1.0 | 1700 | 14.1 ± 0.6 | -85.6 | 30 |
| toy | 1.0 | 1800 | 14.9 ± 0.8 | -84.8 | 29 |
| toy | 1.0 | 1900 | 15.6 ± 0.5 | -84.1 | 28 |
| toy | 1.5 | 1500 | 50.8 ± 5.0 | -60.2 | 64 |
| toy | 1.5 | 1600 | 35.7 ± 2.8 | -72.0 | 54 |
| toy | 1.5 | 1700 | 28.8 ± 1.4 | -77.4 | 48 |
| toy | 1.5 | 1800 | 24.9 ± 1.2 | -80.5 | 44 |
| toy | 1.5 | 1900 | **22.7 ± 1.7** | **-82.2** | 40 |
| OSM | 0.7 | 1500 | 42.2 ± 2.6 | -5.5 | 49 |
| OSM | 0.7 | 1600 | 40.9 ± 2.4 | -8.4 | 45 |
| OSM | 0.7 | 1700 | 40.4 ± 3.0 | -9.5 | 43 |
| OSM | 0.7 | 1800 | 41.2 ± 3.0 | -7.7 | 41 |
| OSM | 0.7 | 1900 | **39.1 ± 2.1** | **-12.3** | 41 |
| OSM | 1.0 | 1500 | 67.4 ± 3.2 | +29.2 | 85 |
| OSM | 1.0 | 1600 | 64.0 ± 3.2 | +22.7 | 74 |
| OSM | 1.0 | 1700 | 60.9 ± 3.4 | +16.7 | 64 |
| OSM | 1.0 | 1800 | 58.0 ± 4.0 | +11.1 | 57 |
| OSM | 1.0 | 1900 | **55.6 ± 1.4** | **+6.6** | 53 |

*How to read:* Rows grouped by fixture and demand; bold = best saturation flow; 1800 is the value used in all other Webster rows.  
*What it shows:* The best value is at the edge of the range in 3 of 4 cases, so the sweep shows sensitivity, not a calibration. On OSM at 1.0 Webster is worse than fixed-time at every saturation flow.  
*Source:* `ai/runs/eval/webster_sensitivity/results.csv`, `ai/runs/eval/*/301b_final/results.csv` · *CSV:* `tables/B9_webster_sweep.csv`

**Table 24 (B10_dqn_vs_webster). How the DQN-vs-Webster conclusion depends on the saturation flow**

| Fixture | Demand | DQN vs Webster s=1800: Δ (%) | p (s=1800) | Best s (veh/h/lane) | DQN vs best Webster: Δ (%) | p (best s) | Seeds won (waiting) |
|---|---|---|---|---|---|---|---|
| toy | 1.0 | +3.1 | 0.2324 | 1500 | +10.5* | 0.0371 | 3/10 |
| toy | 1.5 | -6.1* | 0.0020 | 1900 | +2.9 | 0.3223 | 4/10 |
| OSM | 0.7 | -16.3* | 0.0020 | 1900 | -12.0* | 0.0020 | 10/10 |
| OSM | 1.0 | -23.9* | 0.0020 | 1900 | -20.6* | 0.0020 | 10/10 |

*How to read:* Δ = DQN waiting vs Webster (negative = DQN better); * = p < 0.05; 'seeds won' counts DQN wins against the best-tuned Webster.  
*What it shows:* On toy the 301b claim 'DQN beats Webster at peak' only holds at s = 1800; against the best-tuned Webster DQN is equal (peak) or worse (normal demand). On OSM DQN beats Webster at every saturation flow.  
*Source:* `ai/runs/eval/webster_sensitivity/results.csv`, `ai/runs/eval/*/301b_final/results.csv` · *CSV:* `tables/B10_dqn_vs_webster.csv`

![F08_webster_sweep](figures/F08_webster_sweep.png)

*Figure 11 (F08_webster_sweep). Webster mean waiting ± 95 % CI against saturation flow, with DQN and fixed-time (301b) as horizontal lines, for toy_corridor (1.0, 1.5) and osm_corridor (0.7, 1.0). Relative result on a placeholder fixture, not the real digital twin.*

### 4.7 Calibrated morning peaks (new in v0.3)

The two calibrated scenarios add an IZUM-based top-up on Fevzi Paşa Blv. and Cumhuriyet Blv.: `am_peak` = 07:30–08:30, `am_peak_stress` = the busiest hour, 08:30–09:30. Same trained v1 policies (trained on the placeholder demand only), demand 1.0, 10 held-out seeds, 1 h after warm-up. **The boundary entries are the bottleneck**: about 1,704 (am_peak) and 2,351 (stress) vehicles are still waiting to enter after 1 h under every controller, and the means below do not include them. No signal plan inside the corridor can change that, so the controllers differ by only a few per cent.

**Table 25 (V6_peak_metrics). Morning peaks: traffic per controller (10 seeds, 1 h, demand 1.0)**

| Fixture | Demand | Controller | Mean waiting (s/veh) | Travel time (s/veh) | Completed trips (veh) | Not inserted at end (veh) | Teleports (veh) |
|---|---|---|---|---|---|---|---|
| v1 am_peak | 1.0 | Fixed-time | 275.5 ± 9.2 | 647.8 ± 5.8 | 3984 ± 11 | 1704 | **0.9 ± 0.4** |
| v1 am_peak | 1.0 | Webster | 265.1 ± 14.0 | 639.4 ± 6.2 | **4001 ± 10** | **1686** | 1.2 ± 0.7 |
| v1 am_peak | 1.0 | IPPO (mean of 3 seeds) | 279.9 ± 8.6 | 660.6 ± 5.7 | 3935 ± 5 | 1706 | 0.9 ± 0.3 |
| v1 am_peak | 1.0 | DQN (mean of 3 seeds) | **258.2 ± 9.2** | **634.7 ± 6.2** | 3994 ± 7 | 1690 | 1.1 ± 0.4 |
| v1 am_peak stress | 1.0 | Fixed-time | 289.4 ± 14.5 | 668.7 ± 9.1 | 4058 ± 9 | 2351 | 1.1 ± 1.0 |
| v1 am_peak stress | 1.0 | Webster | **273.9 ± 15.6** | 656.4 ± 10.5 | 4064 ± 6 | 2359 | 1.1 ± 0.6 |
| v1 am_peak stress | 1.0 | IPPO (mean of 3 seeds) | 291.6 ± 7.9 | 678.3 ± 5.2 | 4011 ± 5 | **2344** | **0.9 ± 0.3** |
| v1 am_peak stress | 1.0 | DQN (mean of 3 seeds) | 274.7 ± 7.6 | **654.5 ± 5.2** | **4073 ± 6** | 2353 | 0.9 ± 0.6 |

*How to read:* IPPO and DQN = per-seed mean of the 3 v1 policies; mean ± 95 % CI; 'not inserted' = vehicles still queueing outside a full entry at the end of the hour.  
*What it shows:* DQN waits less than fixed-time (-6.3 % in am_peak, -5.1 % in the stress hour, where Webster does as well); IPPO is no better than fixed-time (+1.6 %, +0.8 %). Teleports stay near 1 per run: the network does not gridlock.  
*Source:* `ai/runs/eval/osm_corridor_v1_{am_peak,am_peak_stress}/v1b_final/results.csv` · *CSV:* `tables/V6_peak_metrics.csv`

**Table 26 (V7_peak_significance). Morning peaks: paired comparison vs fixed-time and Webster**

| Fixture | Demand | Controller | vs | Δ waiting (%) | p (waiting) | Seeds won (waiting) | Δ travel (%) | p (travel) | Seeds won (travel) |
|---|---|---|---|---|---|---|---|---|---|
| v1 am_peak | 1.0 | Webster | Fixed-time | -3.8 | 0.1934 | 8/10 | -1.3* | 0.0195 | 9/10 |
| v1 am_peak | 1.0 | IPPO (mean of 3 seeds) | Fixed-time | +1.6 | 0.0840 | 1/10 | +2.0* | 0.0039 | 1/10 |
| v1 am_peak | 1.0 | DQN (mean of 3 seeds) | Fixed-time | -6.3* | 0.0371 | 7/10 | -2.0* | 0.0195 | 8/10 |
| v1 am_peak | 1.0 | IPPO (mean of 3 seeds) | Webster | +5.5 | 0.0645 | 2/10 | +3.3* | 0.0020 | 0/10 |
| v1 am_peak | 1.0 | DQN (mean of 3 seeds) | Webster | -2.6 | 0.1309 | 8/10 | -0.7 | 0.1934 | 7/10 |
| v1 am_peak stress | 1.0 | Webster | Fixed-time | -5.4 | 0.1602 | 7/10 | -1.8* | 0.0488 | 8/10 |
| v1 am_peak stress | 1.0 | IPPO (mean of 3 seeds) | Fixed-time | +0.8 | 1.0000 | 5/10 | +1.4* | 0.0371 | 2/10 |
| v1 am_peak stress | 1.0 | DQN (mean of 3 seeds) | Fixed-time | -5.1 | 0.0645 | 8/10 | -2.1* | 0.0059 | 9/10 |
| v1 am_peak stress | 1.0 | IPPO (mean of 3 seeds) | Webster | +6.5* | 0.0137 | 1/10 | +3.3* | 0.0039 | 1/10 |
| v1 am_peak stress | 1.0 | DQN (mean of 3 seeds) | Webster | +0.3 | 1.0000 | 5/10 | -0.3 | 0.4922 | 5/10 |

*How to read:* Δ = change of the mean (negative = better); * = Wilcoxon p < 0.05 over 10 seeds; not corrected for multiple comparisons.  
*What it shows:* DQN is significantly better than fixed-time in travel time in both hours, but not better than Webster. IPPO is significantly worse than fixed-time and Webster in travel time: a small loss (about 1.5–3 %), not a collapse.  
*Source:* `ai/runs/eval/osm_corridor_v1_{am_peak,am_peak_stress}/v1b_final/results.csv` · *CSV:* `tables/V7_peak_significance.csv`

![F21_peak_waiting](figures/F21_peak_waiting.png)

*Figure 12 (F21_peak_waiting). Mean waiting time per vehicle ± 95 % CI in the two calibrated morning peaks; vehicles that never entered are not included. Relative result on a placeholder fixture, not the real digital twin.*

### 4.8 Does IPPO stop learning in heavy jams? (new in v0.3)

On the old network IPPO's updates vanished (KL < 1e-4) once the network jammed. To test whether this returns on v1 under heavy demand, IPPO was trained from scratch on `am_peak_stress` with the v1 settings: 3 seeds × 60 episodes of 1 h (demand fixed at 1.0). On the old network the problem showed within the first 60 episodes, so they are compared like for like. These probe policies are not evaluated or used further.

**Table 27 (V8_ippo_stress_probe). IPPO training: old network vs v1 vs the stress peak**

| Training | Run | Demand | Share KL < 1e-4 (%) | Median KL | Mean teleports | Entropy, first → last 5 | Return, first → last 10 | Waiting (s), first → last 10 |
|---|---|---|---|---|---|---|---|---|
| osm_corridor (v0), first 60 episodes | ippo1h_seed0 | 0.80–1.30 | 27 | 0.00041 | 94.0 | 0.36 → 0.20 | -366 → -219 | 157 → 100 |
| osm_corridor (v0), first 60 episodes | ippo1h_seed1 | 0.81–1.29 | 33 | 0.00023 | 98.9 | 0.41 → 0.25 | -354 → -330 | 133 → 141 |
| osm_corridor (v0), first 60 episodes | ippo1h_seed2 | 0.82–1.29 | 35 | 0.00024 | 88.1 | 0.38 → 0.13 | -266 → -467 | 122 → 204 |
| osm_corridor_v1, first 60 episodes | v1six_ppo_seed0 | 0.80–1.30 | 0 | 0.00148 | 0.1 | 0.34 → 0.12 | -82 → -40 | 40 → 31 |
| osm_corridor_v1, first 60 episodes | v1six_ppo_seed1 | 0.81–1.29 | 0 | 0.00152 | 0.1 | 0.36 → 0.12 | -87 → -46 | 41 → 33 |
| osm_corridor_v1, first 60 episodes | v1six_ppo_seed2 | 0.82–1.29 | 0 | 0.00141 | 0.1 | 0.34 → 0.12 | -69 → -48 | 37 → 34 |
| am_peak_stress probe, 60 episodes | v1b_probe_ppo_seed0 | 1.00–1.00 | 0 | 0.00115 | 1.0 | 0.33 → 0.13 | -24 → -12 | 277 → 283 |
| am_peak_stress probe, 60 episodes | v1b_probe_ppo_seed1 | 1.00–1.00 | 0 | 0.00136 | 0.9 | 0.34 → 0.13 | -27 → -12 | 278 → 266 |
| am_peak_stress probe, 60 episodes | v1b_probe_ppo_seed2 | 1.00–1.00 | 0 | 0.00125 | 1.0 | 0.34 → 0.14 | -26 → -12 | 275 → 276 |

*How to read:* First 60 training episodes of each run; 'Share KL < 1e-4' = episodes in which the policy practically did not change.  
*What it shows:* Stress-peak episodes that stalled: 0 of 180 (old network, first 60 episodes: 27–35 %), with about 1 teleport per episode instead of about 90. The return improves as on normal v1 training, but the waiting time does not fall: under this demand there is little for the signals to win.  
*Source:* `ai/runs/ppo_ippo/{osm_corridor/ippo1h,osm_corridor_v1/v1six_ppo,osm_corridor_v1_am_peak_stress/v1b_probe_ppo}_seed*/episodes.csv` · *CSV:* `tables/V8_ippo_stress_probe.csv`

## 5. TASK-302: emergency green corridor

When an emergency vehicle (EV) approaches, the system turns its current intersection and the next two on its route green early, within the safety limits, and then hands the lights back to the normal controller. Each preemption run is compared with the same scenario (same seed, same EV departure times) without preemption. 10 EVs per 1-h run, held-out seeds 1000–1009. **No-yield** = other drivers do not make way; **yield** = SUMO's 'bluelight' device (drivers make way; an EV with a free road may pass a red light).

### 5.1 Original 302 acceptance (fixed-time and the old smoke-MARL baseline)

**Table 28 (C1_302_acceptance). 302 acceptance: EV transit with and without preemption, 10 seeds × 10 EVs (base = fixed-time or the IPPO smoke policy)**

| Fixture | Demand | Base controller | Seeds | EVs | EV median base (s) | EV median preempt (s) | Improvement (median, %) | Wilcoxon p | ≥ 50 %? | Recovered ≤ 180 s (%) | Censored releases | Non-EV travel Δ (%) | Gridlocked runs base / preempt | Induced gridlocks | Safety violations |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toy | 1.0 | Fixed-time | 10 | 100 | 447 | 229 | **48.8** | 0.0020 | no | 88 | 72 | **-24.2** | 0 / 0 | 0 | 0 |
| toy | 1.0 | IPPO smoke | 10 | 100 | 240 | **222** | 7.7 | 0.0020 | no | **97** | 17 | -0.2 | 0 / 0 | 0 | 0 |
| toy | 1.5 | Fixed-time | 10 | 100 | 613 | 302 | **50.7** | 0.0020 | yes | 72 | 230 | **-27.1** | 0 / 0 | 0 | 0 |
| toy | 1.5 | IPPO smoke | 10 | 100 | 290 | **244** | 15.7 | 0.0020 | no | **80** | 112 | -0.5 | 0 / 0 | 0 | 0 |
| OSM | 1.0 | Fixed-time | 10 | 100 | 451 | 396 | 12.2 | 0.4922 | no | 53 | 353 | +10.8 | 0 / 2 | 2 | 0 |
| OSM | 1.0 | IPPO smoke | 10 | 100 | 436 | **370** | **15.1** | 0.0020 | no | **72** | 215 | **+1.2** | 0 / 0 | **0** | 0 |

*How to read:* Improvement = 1 − median(with) / median(without); ≥ 50 % is the task target; 'induced' = gridlocks that occur only with preemption.  
*What it shows:* The ≥ 50 % target is reached only on toy at peak demand against fixed-time (50.7 %). Against the learned baseline the gain is 8–16 %; on OSM 12–15 % with 2 preemption-induced gridlocks under fixed-time.  
*Source:* `ai/runs/emergency/*/302_acceptance/{ev_trips,runs,recoveries}.csv` · *CSV:* `tables/C1_302_acceptance.csv`

**Table 29 (C1b_302_hold_budget). Development iteration kept for transparency: first acceptance run without the 90 s hold budget vs final**

| Fixture | Demand | Base controller | Iteration | Improvement (median, %) | Gridlocked runs base / preempt | Induced gridlocks | Safety violations |
|---|---|---|---|---|---|---|---|
| OSM | 1.0 | Fixed-time | v1: no hold budget | 11.6 | 0 / 3 | 3 | 0 |
| OSM | 1.0 | Fixed-time | final: 90 s hold budget | 12.2 | 0 / 2 | 2 | 0 |
| OSM | 1.0 | IPPO smoke | v1: no hold budget | 15.7 | 0 / 0 | 0 | 0 |
| OSM | 1.0 | IPPO smoke | final: 90 s hold budget | 15.1 | 0 / 0 | 0 | 0 |
| toy | 1.0 | Fixed-time | v1: no hold budget | 48.8 | 0 / 0 | 0 | 0 |
| toy | 1.0 | Fixed-time | final: 90 s hold budget | 48.8 | 0 / 0 | 0 | 0 |
| toy | 1.0 | IPPO smoke | v1: no hold budget | 7.7 | 0 / 0 | 0 | 0 |
| toy | 1.0 | IPPO smoke | final: 90 s hold budget | 7.7 | 0 / 0 | 0 | 0 |
| toy | 1.5 | Fixed-time | v1: no hold budget | 50.7 | 0 / 0 | 0 | 0 |
| toy | 1.5 | Fixed-time | final: 90 s hold budget | 50.7 | 0 / 0 | 0 | 0 |
| toy | 1.5 | IPPO smoke | v1: no hold budget | 15.7 | 0 / 0 | 0 | 0 |
| toy | 1.5 | IPPO smoke | final: 90 s hold budget | 15.7 | 0 / 0 | 0 | 0 |

*How to read:* Same seeds and EVs; only the hold budget differs.  
*What it shows:* The hold budget mainly matters on OSM with fixed-time: it reduced the preemption-induced gridlocks; elsewhere results are unchanged or nearly so.  
*Source:* `ai/runs/emergency/*/302_acceptance_v1_no_hold_budget/`, `ai/runs/emergency/*/302_acceptance/` · *CSV:* `tables/C1b_302_hold_budget.csv`

![F09_ev_acceptance](figures/F09_ev_acceptance.png)

*Figure 13 (F09_ev_acceptance). EV transit time without (grey) and with (orange) preemption, 302 acceptance, toy_corridor (1.0, 1.5) and osm_corridor (1.0); dashed line = 50 % target. Relative result on a placeholder fixture, not the real digital twin.*

### 5.2 302 rerun with the 301b policies (no-yield and yield)

Base controllers: fixed-time, IPPO (3 seeds pooled) and DQN from 301b. The tables below use the spillback guard **on** (as run in the full matrix); on toy the guard never triggers, so toy rows are identical with it off (checked on 20 debug seeds, table C4). OSM with the guard off is in table C4. **IPPO rows on OSM are not valid**: the 30-min-trained IPPO baselines gridlock over 1 h (section 4.4), so preemption mostly measures un-jamming a jammed baseline.

**Table 30 (C2_302r_noyield). 302 rerun, no-yield variant: EV transit per base controller (guard on, 10 seeds × 10 EVs)**

| Fixture | Demand | Base controller | Seeds | EVs | EV median base (s) | EV median preempt (s) | Improvement (median, %) | Wilcoxon p | ≥ 50 %? | Recovered ≤ 180 s (%) | Censored releases | Non-EV travel Δ (%) | Gridlocked runs base / preempt | Induced gridlocks | Safety violations |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toy | 1.0 | Fixed-time | 10 | 100 | 447 | 229 | **48.8** | 0.0020 | no | 88 | 72 | **-24.2** | 0 / 0 | 0 | 0 |
| toy | 1.0 | IPPO (3 seeds pooled) | 30 | 300 | 251 | **219** | 12.7 | 1.9e-09 | no | 97 | 47 | -0.8 | 0 / 0 | 0 | 0 |
| toy | 1.0 | DQN | 10 | 100 | 250 | **219** | 12.2 | 0.0020 | no | **98** | 11 | -0.6 | 0 / 0 | 0 | 0 |
| toy | 1.5 | Fixed-time | 10 | 100 | 613 | 302 | **50.7** | 0.0020 | yes | 72 | 230 | **-27.1** | 0 / 0 | 0 | 0 |
| toy | 1.5 | IPPO (3 seeds pooled) | 30 | 300 | 297 | **242** | 18.5 | 1.9e-09 | no | 84 | 286 | -1.3 | 0 / 0 | 0 | 0 |
| toy | 1.5 | DQN | 10 | 100 | 288 | 244 | 15.4 | 0.0020 | no | **86** | 80 | -0.6 | 0 / 0 | 0 | 0 |
| OSM | 1.0 | Fixed-time | 10 | 100 | 451 | 404 | 10.3 | 1.0000 | no | 50 | 389 | +13.8 | 0 / 3 | 3 | 0 |
| OSM | 1.0 | IPPO (3 seeds pooled) † not valid | 30 | 300 | 646 | 390 | 39.6 | 1.9e-09 | no | 64 | 914 | -17.7 | 22 / 4 | 0 | 0 |
| OSM | 1.0 | DQN | 10 | 100 | 440 | **376** | **14.6** | 0.0020 | no | **65** | 289 | **+1.7** | 2 / 2 | **0** | 0 |

*How to read:* Rows grouped by fixture and demand; bold = best per group; IPPO pools the 3 seeds (30 policy-seed pairs).  
*What it shows:* Against fixed-time on toy the corridor roughly halves EV transit (48.8 % at 1.0, 50.7 % at 1.5) and other traffic gets faster too. Against DQN the gain is 12.2–15.4 % on toy and 14.6 % on OSM.  
*Source:* `ai/runs/emergency/*/302r_noyield/final/{ev_trips,runs,recoveries}.csv` · *CSV:* `tables/C2_302r_noyield.csv`

![F10_ev_302r_noyield](figures/F10_ev_302r_noyield.png)

*Figure 14 (F10_ev_302r_noyield). EV transit without (grey) and with (orange) preemption, 302 rerun no-yield variant, toy_corridor (1.0, 1.5) and osm_corridor (1.0); dashed = 50 % target; † OSM IPPO baselines gridlock (not valid). Relative result on a placeholder fixture, not the real digital twin.*

**Table 31 (C2_302r_yield). 302 rerun, yield variant: EV transit per base controller (guard on, 10 seeds × 10 EVs)**

| Fixture | Demand | Base controller | Seeds | EVs | EV median base (s) | EV median preempt (s) | Improvement (median, %) | Wilcoxon p | ≥ 50 %? | Recovered ≤ 180 s (%) | Censored releases | Non-EV travel Δ (%) | Gridlocked runs base / preempt | Induced gridlocks | Safety violations |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toy | 1.0 | Fixed-time | 10 | 100 | 436 | 224 | **48.6** | 0.0020 | no | 88 | 68 | **-24.2** | 0 / 0 | 0 | 0 |
| toy | 1.0 | IPPO (3 seeds pooled) | 30 | 300 | 240 | **218** | 9.2 | 6.3e-06 | no | 97 | 49 | -1.0 | 0 / 0 | 0 | 0 |
| toy | 1.0 | DQN | 10 | 100 | 240 | 220 | 8.5 | 0.0020 | no | **99** | 8 | -0.2 | 0 / 0 | 0 | 0 |
| toy | 1.5 | Fixed-time | 10 | 100 | 624 | 293 | **53.0** | 0.0020 | yes | 72 | 212 | **-29.3** | 1 / 0 | 0 | 0 |
| toy | 1.5 | IPPO (3 seeds pooled) | 30 | 300 | 294 | **241** | 18.0 | 3.7e-09 | no | 81 | 323 | -1.4 | 0 / 0 | 0 | 0 |
| toy | 1.5 | DQN | 10 | 100 | 283 | **241** | 14.8 | 0.0020 | no | **85** | 87 | -2.6 | 0 / 0 | 0 | 0 |
| OSM | 1.0 | Fixed-time | 9 | 90 | 404 | 376 | 6.9 | 0.3008 | no | 49 | 346 | +5.6 | 2 / 2 | **1** | 0 |
| OSM | 1.0 | IPPO (3 seeds pooled) † not valid | 29 | 290 | 888 | 360 | 59.5 | 6.5e-06 | yes | 66 | 759 | -16.4 | 24 / 7 | 0 | 0 |
| OSM | 1.0 | DQN | 10 | 100 | 432 | **358** | **17.2** | 0.1055 | no | **65** | 253 | **-12.0** | 5 / 2 | 2 | 0 |

*How to read:* Rows grouped by fixture and demand; bold = best per group; IPPO pools the 3 seeds (30 policy-seed pairs).  
*What it shows:* Against fixed-time on toy the corridor roughly halves EV transit (48.6 % at 1.0, 53.0 % at 1.5) and other traffic gets faster too. Against DQN the gain is 8.5–14.8 % on toy and 17.2 % on OSM.  
*Note:* OSM yield, guard on: SUMO 1.28 crashed deterministically in 2 pairs (fixed-time seed 1005; IPPO seed 2 / seed 1008); they are excluded (9 seeds).  
*Source:* `ai/runs/emergency/*/302r_yield/final/{ev_trips,runs,recoveries}.csv` · *CSV:* `tables/C2_302r_yield.csv`

![F11_ev_302r_yield](figures/F11_ev_302r_yield.png)

*Figure 15 (F11_ev_302r_yield). EV transit without (grey) and with (orange) preemption, 302 rerun yield variant, toy_corridor (1.0, 1.5) and osm_corridor (1.0); dashed = 50 % target; † OSM IPPO baselines gridlock (not valid). Relative result on a placeholder fixture, not the real digital twin.*

### 5.3 Spillback (congestion) guard on vs off

**Table 32 (C4_guard_on_off). Spillback guard on vs off: EV improvement and preemption-induced gridlocks**

| Fixture | Seeds | Variant | Demand | Base controller | Guard | Improvement (median, %) | Induced gridlocks | Recovered ≤ 180 s (%) | Safety violations |
|---|---|---|---|---|---|---|---|---|---|
| OSM | held-out 1000–1009 | no-yield | 1.0 | Fixed-time | on | 10.3 | 3 | 50 | 0 |
| OSM | held-out 1000–1009 | no-yield | 1.0 | DQN | on | 14.6 | 0 | 65 | 0 |
| OSM | held-out 1000–1009 | no-yield | 1.0 | Fixed-time | off | **12.2** | **2** | **53** | 0 |
| OSM | held-out 1000–1009 | no-yield | 1.0 | DQN | off | **15.4** | 0 | **68** | 0 |
| OSM | held-out 1000–1009 | yield | 1.0 | Fixed-time | on | 6.9 | 1 | 49 | 0 |
| OSM | held-out 1000–1009 | yield | 1.0 | DQN | on | 17.2 | 2 | 65 | 0 |
| OSM | held-out 1000–1009 | yield | 1.0 | Fixed-time | off | **12.1** | 1 | **57** | 0 |
| OSM | held-out 1000–1009 | yield | 1.0 | DQN | off | **18.7** | **0** | **70** | 0 |
| OSM | debug 2000–2019 | no-yield | 1.0 | Fixed-time | on (first debug run) | 11.7 | 1 | 43 | 0 |
| OSM | debug 2000–2019 | no-yield | 1.0 | Fixed-time | on, exit rule 'none' (shipped guard) | 12.2 | **0** | 49 | 0 |
| OSM | debug 2000–2019 | no-yield | 1.0 | Fixed-time | on, exit rule 'lookahead' | 12.2 | **0** | 49 | 0 |
| OSM | debug 2000–2019 | no-yield | 1.0 | Fixed-time | off | **14.6** | 1 | **55** | 0 |
| toy | debug 2000–2019 | no-yield | 1.0 | Fixed-time | on | 49.8 | 0 | 88 | 0 |
| toy | debug 2000–2019 | no-yield | 1.5 | Fixed-time | on | 53.3 | 0 | 74 | 0 |
| toy | debug 2000–2019 | no-yield | 1.0 | Fixed-time | off | 49.8 | 0 | 88 | 0 |
| toy | debug 2000–2019 | no-yield | 1.5 | Fixed-time | off | 53.3 | 0 | 74 | 0 |

*How to read:* Rows within a group differ only in the guard; bold = best of the group. The held-out matrix used the shipped guard (exit rule 'none').  
*What it shows:* On the 20 debug seeds the shipped guard removed the single induced gridlock (1 → 0), but the first guard-on debug run did not (1 → 1), and on the held-out seeds the guard never helped (lower improvement, equal or more induced gridlocks). It therefore ships off; issue #4 stays open. On toy it never triggers (identical rows).  
*Source:* `ai/runs/emergency/osm_corridor/302r_*{,_guard_off}/final/`, `ai/runs/emergency/*/debug_*/merged/` · *CSV:* `tables/C4_guard_on_off.csv`

### 5.4 Empty-corridor ceiling (best possible improvement)

**Table 33 (C5_empty_corridor_ceiling). Best possible EV improvement: EV time on a nearly empty network with preemption vs the real baselines at demand 1.0**

| Variant | Fixture | No preemption (s) | With preemption (s) | Ceiling vs fixed-time base (%) | Ceiling vs DQN base (%) | Ceiling vs IPPO base (%) | Measured vs DQN (%) |
|---|---|---|---|---|---|---|---|
| no-yield | toy | 274 | 173 | 61 | 31 | 31 | 12.2 |
| no-yield | OSM | 330 | 254 | 44 | 42 | – | 14.6 |
| yield | toy | 172 | 172 | 61 | 28 | 28 | 8.5 |
| yield | OSM | 214 | 215 | 47 | 50 | – | 17.2 |

*How to read:* Demand scale 0.001, seeds 2000–2002, 30 EVs; ceiling = 1 − (empty-network time with preemption) / (baseline median at 1.0). Even a perfect corridor cannot beat it.  
*What it shows:* Against a learned controller the target of 50 % is physically out of reach on toy (ceiling about 28–31 %), because the remaining EV time is mostly driving, not waiting at red lights. With yielding drivers, the bluelight device lets an EV on a free road pass red lights, so preemption adds nothing on an empty network.  
*Note:* OSM IPPO ceiling not shown: the IPPO baselines gridlock, so their median is not a meaningful reference.  
*Source:* `ai/runs/emergency/*/302r_*/empty_corridor/`, `ai/runs/emergency/*/302r_*/final/` · *CSV:* `tables/C5_empty_corridor_ceiling.csv`

### 5.5 302 on osm_corridor_v1 with the v1 policies (new in v0.3)

Same method as 5.2: 10 EVs per 1-h run on the 3.54 km KPI route (free-flow time 196 s), held-out seeds 1000–1009, every preemption run paired with the same run without preemption. Base controllers: fixed-time, Webster, DQN and IPPO (3 v1 policies each). **Green-wave lights:** '6' = the six pilot intersections, as before; '11' = every light on the route. The base controller always drives the same six lights (the v1 policies are trained for six), and the other five run their fixed-time plan between preemptions, so the baseline run is identical in both settings and the difference is the longer green wave alone. Wilcoxon tests run over the 10 scenario seeds (policies averaged per seed).

**Table 34 (E5_302_v1). 302 on osm_corridor_v1: EV transit, recovery, gridlocks and safety**

| Variant | Green-wave lights | Demand | Base controller | Pairs | EV median base (s) | EV median preempt (s) | Improvement (median, %) | Wilcoxon p | ≥ 50 %? | Recovered ≤ 180 s (%) | Recovered ≤ 180 s, six pilots (%) | Censored releases | Non-EV waiting Δ (%) | Gridlocked runs base / preempt | Induced gridlocks | Safety violations |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| no-yield | 6 (pilots) | 1.0 | Fixed-time | 10 | 540 | 450 | **16.6** | 0.0020 | no | 81 | 81 | 113 | **-2.5** | 0 / 0 | 0 | 0 |
| no-yield | 6 (pilots) | 1.0 | Webster | 10 | 486 | 450 | 7.5 | 0.0020 | no | 92 | 92 | 50 | +3.0 | 0 / 0 | 0 | 0 |
| no-yield | 6 (pilots) | 1.0 | DQN (3 seeds pooled) | 30 | 464 | 440 | 5.2 | 0.0020 | no | **97** | **97** | 61 | +2.3 | 0 / 0 | 0 | 0 |
| no-yield | 6 (pilots) | 1.0 | IPPO (3 seeds pooled) | 30 | 469 | **438** | 6.5 | 0.0020 | no | 96 | 96 | 82 | +3.1 | 0 / 0 | 0 | 0 |
| no-yield | 6 (pilots) | 1.5 | Fixed-time | 10 | 654 | 538 | **17.8** | 0.0020 | no | 57 | 57 | 299 | **-8.3** | 1 / 0 | 0 | 0 |
| no-yield | 6 (pilots) | 1.5 | Webster | 10 | 619 | 537 | 13.2 | 0.0020 | no | 66 | 66 | 236 | -8.1 | 1 / 0 | 0 | 0 |
| no-yield | 6 (pilots) | 1.5 | DQN (3 seeds pooled) | 30 | 562 | 534 | 4.9 | 0.0039 | no | **80** | **80** | 393 | +4.0 | 0 / 0 | 0 | 0 |
| no-yield | 6 (pilots) | 1.5 | IPPO (3 seeds pooled) | 30 | 571 | **530** | 7.2 | 0.0020 | no | 78 | 78 | 443 | +4.8 | 0 / 0 | 0 | 0 |
| no-yield | 11 (whole route) | 1.0 | Fixed-time | 10 | 540 | **356** | **34.0** | 0.0020 | no | 89 | 82 | 102 | **-12.9** | 0 / 0 | 0 | 0 |
| no-yield | 11 (whole route) | 1.0 | Webster | 10 | 486 | 360 | 26.0 | 0.0020 | no | 96 | 95 | 35 | -9.7 | 0 / 0 | 0 | 0 |
| no-yield | 11 (whole route) | 1.0 | DQN (3 seeds pooled) | 30 | 464 | 359 | 22.6 | 0.0020 | no | **98** | **98** | 76 | -10.4 | 0 / 0 | 0 | 0 |
| no-yield | 11 (whole route) | 1.0 | IPPO (3 seeds pooled) | 30 | 469 | 363 | 22.6 | 0.0020 | no | 97 | 97 | 89 | -9.7 | 0 / 0 | 0 | 0 |
| no-yield | 11 (whole route) | 1.5 | Fixed-time | 10 | 654 | **404** | **38.3** | 0.0020 | no | 75 | 60 | 267 | **-14.3** | 1 / 0 | 0 | 0 |
| no-yield | 11 (whole route) | 1.5 | Webster | 10 | 619 | 424 | 31.5 | 0.0020 | no | 78 | 69 | 225 | -11.9 | 1 / 0 | 0 | 0 |
| no-yield | 11 (whole route) | 1.5 | DQN (3 seeds pooled) | 30 | 562 | 412 | 26.7 | 0.0020 | no | **89** | **88** | 324 | -7.5 | 0 / 0 | 0 | 0 |
| no-yield | 11 (whole route) | 1.5 | IPPO (3 seeds pooled) | 30 | 571 | 415 | 27.3 | 0.0020 | no | 89 | 86 | 335 | -6.8 | 0 / 0 | 0 | 0 |
| yield | 6 (pilots) | 1.0 | Fixed-time | 10 | 444 | 388 | **12.7** | 0.0020 | no | 79 | 79 | 125 | **-5.6** | 0 / 0 | 0 | 0 |
| yield | 6 (pilots) | 1.0 | Webster | 10 | 406 | 388 | 4.6 | 0.0039 | no | 92 | 92 | 49 | +5.6 | 0 / 0 | 0 | 0 |
| yield | 6 (pilots) | 1.0 | DQN (3 seeds pooled) | 30 | 393 | 388 | 1.3 | 0.0020 | no | **97** | **97** | 57 | +1.3 | 0 / 0 | 0 | 0 |
| yield | 6 (pilots) | 1.0 | IPPO (3 seeds pooled) | 28 | 392 | **382** | 2.6 | 0.0137 | no | 96 | 96 | 59 | +2.7 | 0 / 0 | 0 | 0 |
| yield | 6 (pilots) | 1.5 | Fixed-time | 9 | 535 | 452 | **15.6** | 0.0078 | no | 57 | 57 | 240 | **-16.0** | 1 / 0 | 0 | 0 |
| yield | 6 (pilots) | 1.5 | Webster | 10 | 488 | 460 | 5.9 | 0.0039 | no | 69 | 69 | 200 | -15.3 | 0 / 0 | 0 | 0 |
| yield | 6 (pilots) | 1.5 | DQN (3 seeds pooled) | 27 | 456 | 449 | 1.4 | 0.1602 | no | **81** | **81** | 329 | +5.6 | 0 / 0 | 0 | 0 |
| yield | 6 (pilots) | 1.5 | IPPO (3 seeds pooled) | 29 | 468 | **448** | 4.2 | 0.0039 | no | 77 | 77 | 420 | +0.3 | 0 / 0 | 0 | 0 |
| yield | 11 (whole route) | 1.0 | Fixed-time | 10 | 444 | **333** | **25.1** | 0.0020 | no | 87 | 78 | 118 | **-13.9** | 0 / 0 | 0 | 0 |
| yield | 11 (whole route) | 1.0 | Webster | 9 | 406 | 342 | 16.0 | 0.0039 | no | 96 | 96 | 36 | -6.6 | 0 / 0 | 0 | 0 |
| yield | 11 (whole route) | 1.0 | DQN (3 seeds pooled) | 29 | 393 | 340 | 13.5 | 0.0020 | no | 97 | **99** | 99 | -12.0 | 0 / 0 | 0 | 0 |
| yield | 11 (whole route) | 1.0 | IPPO (3 seeds pooled) | 28 | 392 | 338 | 13.8 | 0.0020 | no | **97** | 97 | 93 | -9.7 | 0 / 0 | 0 | 0 |
| yield | 11 (whole route) | 1.5 | Fixed-time | 10 | 538 | 374 | **30.4** | 0.0020 | no | 74 | 59 | 268 | **-18.7** | 1 / 0 | 0 | 0 |
| yield | 11 (whole route) | 1.5 | Webster | 10 | 488 | 373 | 23.6 | 0.0020 | no | 81 | 74 | 182 | -17.6 | 0 / 0 | 0 | 0 |
| yield | 11 (whole route) | 1.5 | DQN (3 seeds pooled) | 27 | 454 | **369** | 18.8 | 0.0020 | no | **88** | **86** | 318 | -9.5 | 0 / 0 | 0 | 0 |
| yield | 11 (whole route) | 1.5 | IPPO (3 seeds pooled) | 29 | 469 | **369** | 21.3 | 0.0020 | no | 86 | 83 | 401 | -13.2 | 0 / 0 | 0 | 0 |

*How to read:* Improvement = 1 − median(preempt)/median(base) over all EVs of the matched pairs; 'Pairs' = (policy, seed) pairs with both runs (SUMO crashes excluded, Table E7); recovery is shown for every pre-cleared light and for the six pilots only.  
*What it shows:* **50 % is reached in 0 of the 32 conditions**; the best is 38.3 % (Fixed-time base, green wave on 11 lights, demand 1.5, no-yield). Against DQN: 23 % / 27 % with 11 lights. 0 induced gridlocks and 0 safety violations or drift in 1,250 runs.  
*Source:* `ai/runs/emergency/osm_corridor_v1/v1b_302_{noyield,yield}_{six,corridor}/final/` · *CSV:* `tables/E5_302_v1.csv`

![F22_302_v1_six_vs_eleven](figures/F22_302_v1_six_vs_eleven.png)

*Figure 16 (F22_302_v1_six_vs_eleven). Median EV transit improvement on osm_corridor_v1 per base controller and demand, green wave on the six pilots (plain) or on all 11 lights of the route (hatched). Relative result on a placeholder fixture, not the real digital twin.*

**Table 35 (E6_302_v1_extension). Extending the green wave from 6 to 11 lights (matched pairs)**

| Variant | Demand | Base controller | Pairs | EV median base (s) | EV median, 6 lights (s) | EV median, 11 lights (s) | Improvement, 6 lights (%) | Improvement, 11 lights (%) | Gain (pp) | Wilcoxon p | Seeds better |
|---|---|---|---|---|---|---|---|---|---|---|---|
| no-yield | 1.0 | Fixed-time | 10 | 540 | 450 | 356 | 16.6 | 34.0 | +17.4 | 0.0020 | 10/10 |
| no-yield | 1.0 | Webster | 10 | 486 | 450 | 360 | 7.5 | 26.0 | +18.5 | 0.0020 | 10/10 |
| no-yield | 1.0 | DQN (3 seeds pooled) | 30 | 464 | 440 | 359 | 5.2 | 22.6 | +17.5 | 0.0020 | 10/10 |
| no-yield | 1.0 | IPPO (3 seeds pooled) | 30 | 469 | 438 | 363 | 6.5 | 22.6 | +16.1 | 0.0020 | 10/10 |
| no-yield | 1.5 | Fixed-time | 10 | 654 | 538 | 404 | 17.8 | 38.3 | +20.5 | 0.0020 | 10/10 |
| no-yield | 1.5 | Webster | 10 | 619 | 537 | 424 | 13.2 | 31.5 | +18.3 | 0.0020 | 10/10 |
| no-yield | 1.5 | DQN (3 seeds pooled) | 30 | 562 | 534 | 412 | 4.9 | 26.7 | +21.8 | 0.0020 | 10/10 |
| no-yield | 1.5 | IPPO (3 seeds pooled) | 30 | 571 | 530 | 415 | 7.2 | 27.3 | +20.1 | 0.0020 | 10/10 |
| yield | 1.0 | Fixed-time | 10 | 444 | 388 | 333 | 12.7 | 25.1 | +12.4 | 0.0020 | 10/10 |
| yield | 1.0 | Webster | 9 | 406 | 386 | 342 | 4.9 | 16.0 | +11.1 | 0.0039 | 9/9 |
| yield | 1.0 | DQN (3 seeds pooled) | 29 | 393 | 388 | 340 | 1.1 | 13.5 | +12.3 | 0.0020 | 10/10 |
| yield | 1.0 | IPPO (3 seeds pooled) | 28 | 392 | 382 | 338 | 2.6 | 13.8 | +11.2 | 0.0020 | 10/10 |
| yield | 1.5 | Fixed-time | 9 | 535 | 452 | 375 | 15.6 | 29.9 | +14.3 | 0.0039 | 9/9 |
| yield | 1.5 | Webster | 10 | 488 | 460 | 373 | 5.9 | 23.6 | +17.7 | 0.0020 | 10/10 |
| yield | 1.5 | DQN (3 seeds pooled) | 26 | 454 | 448 | 369 | 1.2 | 18.7 | +17.5 | 0.0020 | 10/10 |
| yield | 1.5 | IPPO (3 seeds pooled) | 26 | 466 | 449 | 369 | 3.6 | 20.8 | +17.2 | 0.0020 | 10/10 |

*How to read:* Only pairs present in both settings and with an identical baseline run; p and 'seeds better' compare the EV transit with the green wave, 11 vs 6 lights, per scenario seed.  
*What it shows:* Eleven lights add 11–22 percentage points in every condition and on every seed: they roughly double the gain against fixed-time and multiply it several times against the learned controllers.  
*Note:* Non-EV traffic also gains with 11 lights (Table E5: waiting −7 to −19 % instead of about 0 to +6 %). The five extra lights run an untuned equal-split plan, so the extra green for the main road helps; with tuned plans this side effect may shrink.  
*Source:* `ai/runs/emergency/osm_corridor_v1/v1b_302_{noyield,yield}_{six,corridor}/final/` · *CSV:* `tables/E6_302_v1_extension.csv`

**Table 36 (E7_302_v1_missing). Pairs lost to SUMO crashes (yield variant only)**

| Variant | Green-wave lights | Demand | Base controller | Expected | Present | Missing | Lost pairs (policy seed) |
|---|---|---|---|---|---|---|---|
| yield | 6 (pilots) | 1.0 | IPPO (3 seeds pooled) | 30 | 28 | 2 | ippo_s0 1000, ippo_s1 1002 |
| yield | 6 (pilots) | 1.5 | Fixed-time | 10 | 9 | 1 | fixed_time 1007 |
| yield | 6 (pilots) | 1.5 | DQN (3 seeds pooled) | 30 | 27 | 3 | dqn_s0 1002, dqn_s0 1003, dqn_s1 1007 |
| yield | 6 (pilots) | 1.5 | IPPO (3 seeds pooled) | 30 | 29 | 1 | ippo_s0 1009 |
| yield | 11 (whole route) | 1.0 | Webster | 10 | 9 | 1 | webster 1007 |
| yield | 11 (whole route) | 1.0 | DQN (3 seeds pooled) | 30 | 29 | 1 | dqn_s2 1005 |
| yield | 11 (whole route) | 1.0 | IPPO (3 seeds pooled) | 30 | 28 | 2 | ippo_s0 1000, ippo_s1 1002 |
| yield | 11 (whole route) | 1.5 | DQN (3 seeds pooled) | 30 | 27 | 3 | dqn_s0 1002, dqn_s1 1007, dqn_s2 1008 |
| yield | 11 (whole route) | 1.5 | IPPO (3 seeds pooled) | 30 | 29 | 1 | ippo_s2 1004 |

*How to read:* Expected = 10 seeds × policies; a lost pair is excluded from both of its runs.  
*What it shows:* 15 of 640 pairs are missing, all in the yield variant; no condition lost more than 3 of 30 or 1 of 10.  
*Note:* SUMO 1.28 segfaults inside its sublane lane-change model (MSLCM_SL2015 → MSLCHelper::getRoundaboutDistBonus) in the yield variant (sublane model + bluelight device). Every crash repeated at the same run on retry and when run alone; the same no-preemption runs crash in both light settings. The other controllers of a crashed job were rerun one per process. Separately, 2 of 149 yield baselines differ by 0.4–2.4 % between the two light settings although they should be identical, and did not reproduce when rerun; likely the same SUMO memory error (unproven). Table E6 drops them; conclusions do not change.  
*Source:* `ai/runs/emergency/osm_corridor_v1/v1b_302_{noyield,yield}_{six,corridor}/final/`, `ai/runs/v1b_logs/` · *CSV:* `tables/E7_302_v1_missing.csv`

## 6. TASK-303: forecasting and LLM decision support

### 6.1 15-min density forecast (rolling-origin backtest)

Data: 28 simulated days on toy_corridor, calibrated from real IZUM counts (day-of-week factors, tidal peak ratio), with 22 injected lane closures; 12 arterial detectors, 5-min bins. Target: density 15 min ahead. 14 training + 14 test days, an origin every 15 min (1343 origins), models refitted daily on past data only. IZUM itself has no consecutive 15-min windows, so it is used for calibration and a day-ahead check only.

**Table 37 (D1_forecast_errors). 15-min density forecast error by model: all test origins and peak hours (toy_corridor, simulated detectors)**

| Scope | Model | MAE | RMSE | MAPE (%) | MASE |
|---|---|---|---|---|---|
| all origins | Naive (last value) | 2.35 | 4.04 | 26.6 | 0.951 |
| all origins | Seasonal-naive (same time yesterday) | 3.35 | 5.84 | 38.6 | 1.356 |
| all origins | Seasonal-naive (same time last week) | 2.49 | 4.68 | 26.9 | 1.009 |
| all origins | ETS (Holt-Winters) | 1.99 | 3.57 | 22.6 | 0.806 |
| all origins | GBM (gradient boosting) | **1.77** | **3.27** | **19.8** | **0.718** |
| peak 07–10, 16–20 | Naive (last value) | 3.82 | 5.75 | 21.9 | 1.550 |
| peak 07–10, 16–20 | Seasonal-naive (same time yesterday) | 5.95 | 8.93 | 37.5 | 2.411 |
| peak 07–10, 16–20 | Seasonal-naive (same time last week) | 4.28 | 7.27 | 23.7 | 1.736 |
| peak 07–10, 16–20 | ETS (Holt-Winters) | 3.30 | 5.18 | 19.2 | 1.338 |
| peak 07–10, 16–20 | GBM (gradient boosting) | **3.00** | **4.97** | **16.8** | **1.216** |

*How to read:* Errors in veh/km/lane (MAPE in %, MASE unitless); lower is better; bold = best per scope.  
*What it shows:* GBM is best on every error measure, overall and at peak, and beats all baselines on all 12 detectors (Wilcoxon p < 1e-120). At peak hours every model's error is larger, and MASE > 1 there for all of them.  
*Note:* Pooled MAE re-computed from the raw forecasts for this report: max difference 0.0e+00.  
*Source:* `ai/runs/forecasting/toy_28d/backtest/metrics.json`, `…/forecasts.npz` · *CSV:* `tables/D1_forecast_errors.csv`

**Table 38 (D2_forecast_per_detector). Forecast MAE per detector (veh/km/lane) and per-detector wins**

| Detector | Naive | Seasonal-naive (day) | Seasonal-naive (week) | ETS | GBM |
|---|---|---|---|---|---|
| alsancak_station:eb | 2.30 | 3.06 | 2.54 | 1.96 | 1.71 |
| alsancak_station:wb | 2.68 | 3.89 | 2.84 | 2.24 | 2.08 |
| lozan:eb | 2.03 | 2.88 | 2.22 | 1.81 | 1.50 |
| lozan:wb | 2.50 | 3.56 | 2.60 | 2.04 | 1.89 |
| montro:eb | 2.26 | 3.21 | 2.41 | 2.14 | 1.71 |
| montro:wb | 2.45 | 3.33 | 2.50 | 1.87 | 1.76 |
| basmane:eb | 2.53 | 3.44 | 2.53 | 2.17 | 1.89 |
| basmane:wb | 2.14 | 3.20 | 2.27 | 1.77 | 1.63 |
| cankaya:eb | 2.60 | 3.86 | 2.80 | 2.38 | 2.03 |
| cankaya:wb | 1.93 | 2.84 | 2.01 | 1.57 | 1.48 |
| konak_pier:eb | 2.68 | 4.11 | 3.07 | 2.31 | 2.04 |
| konak_pier:wb | 2.06 | 2.78 | 2.09 | 1.61 | 1.54 |

*How to read:* One row per detector (intersection : direction); bold = best model on that detector.  
*What it shows:* GBM has the lowest MAE on 12/12 detectors vs naive, 12/12 vs seasonal-naive (day) and 12/12 vs seasonal-naive (week).  
*Source:* `ai/runs/forecasting/toy_28d/backtest/metrics.json` · *CSV:* `tables/D2_forecast_per_detector.csv`

**Table 39 (D3_izum_day_ahead). Supplementary check on real IZUM counts: day-ahead peak-window forecast (veh/h)**

| Model | MAE (veh/h) | RMSE (veh/h) | MAPE (%) |
|---|---|---|---|
| Naive (last value) | 604 | 1403 | 20.3 |
| Seasonal-naive (same time last week) | 433 | 1280 | 15.5 |
| GBM (gradient boosting) | **407** | **990** | **14.4** |

*How to read:* 16 real count series, test 2025-10-24 – 2026-10-23, 3112 forecasts; not a 15-min forecast.  
*What it shows:* On real data GBM is also the most accurate of the three, but the margin over 'same time last week' is small in MAPE.  
*Note:* MASE not computed for IZUM (no consecutive in-sample naive scale).  
*Source:* `ai/runs/forecasting/toy_28d/backtest/metrics.json (izum)` · *CSV:* `tables/D3_izum_day_ahead.csv`

![F12_forecast_example](figures/F12_forecast_example.png)

*Figure 17 (F12_forecast_example). Actual vs forecast density 15 min ahead at detector konak_pier:wb on 2026-03-17 (test day) around an injected lane closure 14:05–14:25 (an injected lane closure on a test day). The closure shows as a dip and a later spike; every model reacts about one step late, which is why plain forecasts make poor alarms (Table D4). toy_corridor simulated detectors. Relative result on a placeholder fixture, not the real digital twin.*

![F13_forecast_errors](figures/F13_forecast_errors.png)

*Figure 18 (F13_forecast_errors). MAE and RMSE per forecast model, all test origins and peak hours, toy_corridor simulated detectors. Relative result on a placeholder fixture, not the real digital twin.*

### 6.2 Bottleneck alerts (density > 40 veh/km/lane in 15 min)

**Table 40 (D4_bottleneck_alerts). Bottleneck alerts: Gaussian forecast thresholds vs the incident-aware classifier (toy_corridor, 14 test days)**

| Method | Alert level P ≥ | Precision | Recall | F1 | Alerts | Onsets anticipated |
|---|---|---|---|---|---|---|
| naive (Gaussian) | 0.5 | 0.37 | **0.37** | 0.37 | 54 | 0/19 |
| naive (Gaussian) | 0.3 | 0.32 | **0.39** | 0.35 | 65 | 0/19 |
| gbm (Gaussian) | 0.5 | 0.36 | 0.07 | 0.12 | 11 | 0/19 |
| gbm (Gaussian) | 0.3 | 0.33 | 0.07 | 0.12 | 12 | 0/19 |
| classifier, no incident flags | 0.5 | 0.50 | 0.15 | 0.23 | 16 | 0/19 |
| classifier, no incident flags | 0.3 | 0.36 | 0.22 | 0.28 | 33 | 1/19 |
| classifier + incident flags | 0.5 | **0.70** | 0.30 | **0.42** | 23 | 1/19 |
| classifier + incident flags | 0.3 | **0.57** | 0.37 | **0.45** | 35 | 2/19 |

*How to read:* 54 events above the threshold (38 during or after an incident); bold = best per alert level; 'onsets' = jams caught before they started.  
*What it shows:* Plain forecasts are poor alarm systems (GBM recall 0.07). Adding incident information from cameras raises F1 to 0.45, but only 1–2 of 19 jam onsets are anticipated and there are only 54 events, so these numbers are uncertain.  
*Source:* `ai/runs/forecasting/toy_28d/alerts/alerts.json`, `…/alerts/summary.md` · *CSV:* `tables/D4_bottleneck_alerts.csv`

### 6.3 LLM briefings from system logs

20 synthetic 1.5-h SUMO scenarios with 32 injected incidents (accidents, lane closures), 17 EVs handled by 302 preemption, queue episodes and 5 sensor faults; a ground-truth manifest records what was injected. Pipeline: logs → numbered fact sheet → local LLM (temperature 0, JSON) → grounding validator → one retry → template fallback. synthetic_v2 adds 66 forecast alerts from the incident-aware classifier.

**Table 41 (D5_llm_comparison). LLM briefings: template vs qwen3:4b-instruct vs qwen3:8b on 20 synthetic scenarios**

| Log set | Provider | Incident recall | EV recall | Sensor faults | Forecast alerts | False incident alerts | Ungrounded items | First attempt passes | Retries | Fallbacks | Mean s / briefing | Median s / briefing | Accepted |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| synthetic_v1 | template (no model) | 32/32 | 17/17 | 5/5 | – | 0 | 0 | – | – | – | 0.0 | 0.0 | yes |
| synthetic_v1 | qwen3:4b-instruct | 32/32 | 15/17 | 5/5 | – | 0 | 0 | 18/20 | 2 | 0 | 13.5 | 10.7 | yes |
| synthetic_v1 | qwen3:8b | 31/32 | 13/17 | 5/5 | – | 0 | 0 | 14/20 | 6 | 1 | 23.6 | 16.8 | yes |
| synthetic_v2 | template (no model) | 32/32 | 17/17 | 5/5 | 63/66 | 0 | 0 | – | – | – | 0.0 | 0.0 | yes |
| synthetic_v2 | qwen3:4b-instruct | 31/32 | 14/17 | 5/5 | 46/66 | 0 | 0 | 18/20 | 2 | 2 | 19.3 | 17.3 | yes |

*How to read:* Counts are 'reported / injected'; 'ungrounded' = claims in the final briefing not backed by a fact; acceptance = recall ≥ 0.9 and 0 ungrounded; bold = best per log set.  
*What it shows:* The default local model qwen3:4b-instruct reported all 32 incidents with 0 ungrounded claims and passed the validator on the first try in 18/20 scenarios; the larger qwen3:8b was slower and missed more. The template (no model) is the reference: complete but not natural language.  
*Source:* `ai/runs/decision_support/synthetic_v{1,2}/eval_*/metrics.json` · *CSV:* `tables/D5_llm_comparison.csv`

![F14_llm](figures/F14_llm.png)

*Figure 19 (F14_llm). Recall per item type, first-attempt pass rate and mean time per briefing for the template and two local LLMs (v1 = synthetic_v1, v2 = with forecast alerts); synthetic logs from the toy_corridor placeholder fixture, not real system logs.*

**Table 42 (D6_adversarial_tests). Adversarial grounding tests: is a wrong briefing rejected?**

| Test case | Injected error | Rejected? |
|---|---|---|
| bornova | Invented place: 'Traffic also backed up in Bornova [F1]' | rejected |
| invented_road | Invented road: 'Ataturk Boulevard was jammed' | rejected |
| wrong_time | Wrong time: 'It began at 07:50' | rejected |
| uncited_number | Number not in the cited fact: 'About 45 vehicles' | rejected |
| unknown_fact | Citation of a fact that does not exist: [F99] | rejected |
| wrong_intersection_field | Alert placed at an intersection its facts do not name | rejected |
| invented_intersection_id | Non-pilot intersection id 'bornova_square' | rejected |
| wrong_time_range | Alert time range outside the cited facts | rejected |
| accident_vs_closure | Lane closure described as a crash (accident) | rejected |
| injuries | Invented injuries: 'Two people were injured' | rejected |
| fire | Invented fire: 'A fire was reported' | rejected |
| place_not_in_cited_fact | Place named that the cited fact does not contain | rejected |
| wrong_date | Wrong date: 'On 2026-03-15' | rejected |
| forecast_alert_fact_template_and_grounding | Prediction word ('predicted to jam') without a cited forecast fact | rejected |

*How to read:* Each row injects one error into an otherwise valid briefing; 'rejected' = the validator caught it (unit test passed in this run).  
*What it shows:* Injected errors rejected: 14/14. Known limit: the validator is lexical, so a number written as a word ('two') or an off-rule severity can still pass.  
*Source:* `ai/tests/unit/test_decision_support.py` · *CSV:* `tables/D6_adversarial_tests.csv`

## 7. Limitations and open issues

- **Placeholder networks.** Every number is a relative comparison on toy_corridor, osm_corridor or osm_corridor_v1. The real network, confirmed TLS ids and calibrated O/D demand are pending from the simulation module; the onboarding kit (`python -m corridor_ai.onboarding`) is ready to convert them.

- **SUMO crashes in the yield variant.** SUMO 1.28 segfaults deterministically in its sublane model in 15 of 320 yield pairs on v1 (Table E7) and 2 of 50 on v0; 2 more yield baselines were not reproducible. The yield results rest on the remaining matched pairs. A newer SUMO release may fix this; to be checked before the real network.

- **Morning peaks.** The calibrated peaks are limited by the boundary entries (1,700–2,350 vehicles never enter in 1 h), so they hardly separate the controllers. The policies were not trained on them.

- **Issue #4 (spillback-aware preemption), open.** With fixed-time base control on OSM, preemption caused gridlock in 2 of 10 held-out seeds. The experimental guard helped on debug seeds but not on held-out seeds (Table C4), so it ships off. On osm_corridor_v1 preemption caused no gridlock in any run (Table E5), without the guard. Must still be checked on the real network.

- **Webster saturation flow.** 1800 veh/h/lane is an ASSUMPTION; the best value lies at the edge of the swept range in 3 of 4 cases and the toy DQN-vs-Webster ranking depends on it (Table B10). Measured values per approach are requested from the analysis module.

- **IPPO.** On osm_corridor_v1 the training stall did not occur, not even in the saturated stress peak (Tables V3, V4, V8), but IPPO is slightly worse than fixed-time there (Table V7). On the old osm_corridor, the 30-min-trained IPPO gridlocks OSM over 1 h, and retraining on 1-h episodes did not fix it (Tables B6–B8): under high demand the PPO updates vanish while value error and teleports explode. DQN remains the main learned controller. Next levers: reward shaping that penalises spillback, a centralised critic (MAPPO), curriculum on demand.

- **IZUM data gaps.** IZUM has no consecutive 15-min windows, so the 15-min forecast is validated on simulated detectors (IZUM-calibrated) and only a day-ahead check runs on real counts. Accident-aware alerts need accident training data.

- **Statistics.** 10 seeds per condition; Wilcoxon tests are not corrected for multiple comparisons. On toy and osm_corridor DQN has one training seed only; on osm_corridor_v1 it has three.

- **LLM.** Evaluated on synthetic logs only; the grounding validator is lexical.

## 8. Inconsistencies between documents and raw data

**Table 43 (X1_inconsistencies). Statements in PRs / README that differ from the raw outputs**

| Where | Stated | Raw data | Resolution |
|---|---|---|---|
| README (302 rerun), PR #8 | 0 violations in 678 runs (598 matrix + 80 guard-off) | runs.csv: 596 matrix + 80 guard-off = 676 runs (all 0 violations) | use raw count; the conclusion (0 violations) is unchanged |
| PR #3, README (302) | acceptance = 240 runs | 302_acceptance: 120 runs; first run without hold budget: 120 | 240 = both iterations; reported separately in A2 |
| PR #3, README (302) | physical ceiling ≈ 26 % (empty corridor 178 s vs MARL baseline 241 s) | empty-corridor run (302r): preempt median 173 s, mean 178 s; 178 is a mean, 241 a median | use 302r medians (Table C5: 31 % no-yield vs DQN) |
| PR #3 | OSM corridor 2.97 km | corridor.yaml after PR #13: 3.18 km (edge missing from the old sum) | use 3.18 km; EV times unaffected (tripinfo) |
| README tests table | 145 unit + 24 SUMO | 207 unit + 46 SUMO on develop | README table is stale; use A3/A4 |
| PRs #12, #14, #15 | 147 / 150 / 147 unit tests | 155–159 at their merge commits | PRs counted their branch before sibling PRs merged; use A3 |
| README (302 rerun) table header | 'Spillback guard: off' for all rows | toy rows come from guard-on runs (302r_*/final); identical to guard-off on toy (debug seeds) | state the guard per table (C2, C4) |
| 302 summary.md (all) | non-EV Δ computed from unrounded values | runs.csv stores non-EV times rounded to 0.1 s; recomputed Δ differs by ≤ 0.2 pp | report raw-CSV values |
| README (302 rerun), PR #8 | guard reduced the induced gridlocks on the 20 debug seeds from 1 to 0 | true for the shipped guard (debug_exit_none: 0 induced) but not for the first guard-on debug run (debug_guard_true: 1 induced, same summary config text) | both shown in Table C4; conclusion (guard ships off) unchanged |
| Request: 'IPPO 1-hour PR' | PR exists | no PR found (gh pr list); results only in ai/runs/eval/*/ippo1h_final | results reported here from raw outputs |
| ai/runs/*.csv readers | – | OSM TLS ids contain '#', so pandas comment='#' truncates rows (found while building this report) | report reader skips only the first comment line |
| ai/configs/fixtures.yaml (osm_corridor_v1_am_peak_stress), before v0.3 | under fixed-time and Webster control this network gridlocks | v1b_final: teleports 1.1 per run, 0 gridlocks; 2,355 vehicles not inserted at the end | it saturates at the entries, it does not gridlock; description corrected |

*How to read:* Each row: where the statement is, what it says, what the raw data says, and what this report uses.  
*What it shows:* None of them changes a conclusion; this report always uses the raw data.  
*Source:* `PR descriptions (gh pr view)`, `ai/README.md`, `ai/runs/` · *CSV:* `tables/X1_inconsistencies.csv`

## Appendix: per-seed tables

**Table 44 (P1_301b_per_seed). 301b mean waiting (s/veh) per seed, every policy**

| Fixture | Demand | Seed | Fixed-time | Webster | IPPO (mean of 3 seeds) | IPPO seed 0 | IPPO seed 1 | IPPO seed 2 | DQN |
|---|---|---|---|---|---|---|---|---|---|
| OSM | 0.7 | 1000 | 46.2 | 48.8 | 35.8 | 34.3 | 33.0 | 40.2 | 38.6 |
| OSM | 0.7 | 1001 | 45.0 | 40.0 | 35.2 | 35.9 | 35.7 | 33.9 | 34.7 |
| OSM | 0.7 | 1002 | 48.6 | 42.3 | 39.2 | 40.0 | 38.2 | 39.3 | 36.9 |
| OSM | 0.7 | 1003 | 43.6 | 39.5 | 33.2 | 33.7 | 33.0 | 32.9 | 32.5 |
| OSM | 0.7 | 1004 | 47.5 | 44.0 | 38.1 | 38.3 | 38.6 | 37.3 | 36.7 |
| OSM | 0.7 | 1005 | 48.8 | 41.6 | 32.6 | 34.5 | 31.6 | 31.8 | 35.3 |
| OSM | 0.7 | 1006 | 42.6 | 45.5 | 37.8 | 39.7 | 39.6 | 34.0 | 34.3 |
| OSM | 0.7 | 1007 | 41.6 | 36.5 | 30.5 | 31.1 | 30.9 | 29.5 | 31.4 |
| OSM | 0.7 | 1008 | 43.1 | 38.1 | 33.4 | 33.7 | 34.5 | 32.1 | 33.7 |
| OSM | 0.7 | 1009 | 39.0 | 35.4 | 28.8 | 30.3 | 28.4 | 27.6 | 30.4 |
| OSM | 1.0 | 1000 | 51.3 | 56.7 | 47.4 | 46.4 | 50.6 | 45.2 | 44.7 |
| OSM | 1.0 | 1001 | 55.6 | 56.9 | 50.5 | 52.7 | 50.6 | 48.3 | 45.9 |
| OSM | 1.0 | 1002 | 49.9 | 56.9 | 46.9 | 45.6 | 50.2 | 44.8 | 42.1 |
| OSM | 1.0 | 1003 | 49.1 | 61.5 | 50.9 | 64.2 | 46.8 | 41.7 | 43.0 |
| OSM | 1.0 | 1004 | 56.1 | 60.1 | 48.8 | 50.2 | 46.1 | 50.2 | 41.3 |
| OSM | 1.0 | 1005 | 53.8 | 57.9 | 53.7 | 56.8 | 51.5 | 52.8 | 47.1 |
| OSM | 1.0 | 1006 | 50.9 | 55.4 | 55.2 | 52.0 | 61.1 | 52.6 | 42.7 |
| OSM | 1.0 | 1007 | 51.0 | 56.3 | 46.3 | 44.9 | 47.4 | 46.7 | 46.0 |
| OSM | 1.0 | 1008 | 56.0 | 70.2 | 61.4 | 62.5 | 65.2 | 56.5 | 49.7 |
| OSM | 1.0 | 1009 | 47.9 | 47.8 | 44.8 | 48.2 | 41.1 | 44.9 | 38.8 |
| OSM | 1.5 | 1000 | 95.2 | 167.7 | 161.1 | 177.7 | 147.8 | 157.8 | 145.2 |
| OSM | 1.5 | 1001 | 120.0 | 160.8 | 167.5 | 159.7 | 178.5 | 164.4 | 174.5 |
| OSM | 1.5 | 1002 | 156.4 | 182.1 | 155.3 | 151.9 | 171.8 | 142.1 | 152.6 |
| OSM | 1.5 | 1003 | 138.3 | 170.3 | 165.8 | 167.2 | 169.3 | 161.0 | 161.0 |
| OSM | 1.5 | 1004 | 214.5 | 219.9 | 193.6 | 193.0 | 178.1 | 209.8 | 194.7 |
| OSM | 1.5 | 1005 | 176.2 | 191.0 | 182.5 | 184.2 | 188.7 | 174.6 | 201.2 |
| OSM | 1.5 | 1006 | 196.6 | 188.0 | 183.5 | 192.3 | 171.8 | 186.3 | 191.7 |
| OSM | 1.5 | 1007 | 115.8 | 189.5 | 160.3 | 159.8 | 172.0 | 149.2 | 165.7 |
| OSM | 1.5 | 1008 | 187.9 | 158.5 | 188.8 | 177.9 | 203.0 | 185.6 | 158.7 |
| OSM | 1.5 | 1009 | 151.9 | 183.1 | 144.6 | 133.5 | 145.5 | 154.8 | 157.0 |
| toy | 0.7 | 1000 | 92.2 | 13.0 | 14.8 | 15.3 | 15.2 | 14.0 | 13.8 |
| toy | 0.7 | 1001 | 95.0 | 12.6 | 15.0 | 15.3 | 14.1 | 15.8 | 12.9 |
| toy | 0.7 | 1002 | 91.3 | 12.9 | 14.4 | 14.7 | 14.7 | 13.8 | 13.1 |
| toy | 0.7 | 1003 | 94.1 | 13.6 | 14.4 | 14.8 | 14.0 | 14.4 | 13.4 |
| toy | 0.7 | 1004 | 89.3 | 14.5 | 14.7 | 14.8 | 14.6 | 14.5 | 13.1 |
| toy | 0.7 | 1005 | 91.6 | 13.8 | 13.8 | 14.9 | 13.4 | 13.1 | 13.3 |
| toy | 0.7 | 1006 | 95.4 | 13.5 | 14.6 | 14.6 | 16.0 | 13.3 | 12.9 |
| toy | 0.7 | 1007 | 88.5 | 13.1 | 14.4 | 15.2 | 12.9 | 14.9 | 13.5 |
| toy | 0.7 | 1008 | 100.9 | 13.8 | 14.7 | 14.5 | 15.4 | 14.2 | 14.1 |
| toy | 0.7 | 1009 | 92.5 | 13.7 | 15.1 | 14.5 | 15.3 | 15.6 | 14.1 |
| toy | 1.0 | 1000 | 95.0 | 14.7 | 15.8 | 15.3 | 15.5 | 16.6 | 15.7 |
| toy | 1.0 | 1001 | 94.8 | 14.3 | 15.9 | 15.4 | 15.3 | 16.8 | 15.1 |
| toy | 1.0 | 1002 | 103.2 | 16.2 | 16.7 | 17.3 | 15.6 | 17.3 | 16.4 |
| toy | 1.0 | 1003 | 96.8 | 13.6 | 15.6 | 15.6 | 15.2 | 16.2 | 15.4 |
| toy | 1.0 | 1004 | 98.2 | 15.1 | 16.2 | 16.9 | 15.0 | 16.7 | 15.6 |
| toy | 1.0 | 1005 | 95.1 | 13.2 | 15.4 | 16.2 | 14.5 | 15.6 | 15.7 |
| toy | 1.0 | 1006 | 96.8 | 15.4 | 16.4 | 17.0 | 16.2 | 16.1 | 15.3 |
| toy | 1.0 | 1007 | 100.0 | 15.3 | 16.8 | 16.9 | 17.5 | 16.2 | 15.1 |
| toy | 1.0 | 1008 | 96.3 | 14.6 | 15.9 | 16.2 | 16.8 | 14.7 | 14.5 |
| toy | 1.0 | 1009 | 101.9 | 16.6 | 17.4 | 16.5 | 19.1 | 16.6 | 14.9 |
| toy | 1.5 | 1000 | 153.0 | 28.2 | 29.8 | 28.9 | 29.8 | 30.6 | 27.2 |
| toy | 1.5 | 1001 | 132.9 | 23.9 | 22.3 | 21.5 | 22.9 | 22.6 | 21.3 |
| toy | 1.5 | 1002 | 122.2 | 24.1 | 24.3 | 23.1 | 25.7 | 24.2 | 23.7 |
| toy | 1.5 | 1003 | 119.9 | 23.0 | 22.5 | 21.6 | 22.8 | 23.1 | 22.7 |
| toy | 1.5 | 1004 | 119.5 | 24.8 | 23.8 | 23.8 | 24.0 | 23.5 | 22.9 |
| toy | 1.5 | 1005 | 111.4 | 25.3 | 22.8 | 20.8 | 24.2 | 23.4 | 21.1 |
| toy | 1.5 | 1006 | 129.5 | 25.7 | 26.3 | 27.1 | 26.9 | 25.0 | 24.1 |
| toy | 1.5 | 1007 | 119.8 | 25.6 | 25.9 | 25.1 | 26.5 | 26.0 | 24.4 |
| toy | 1.5 | 1008 | 124.6 | 22.0 | 24.6 | 25.0 | 24.0 | 24.7 | 21.7 |
| toy | 1.5 | 1009 | 142.5 | 25.8 | 28.0 | 26.7 | 27.0 | 30.2 | 24.4 |

*How to read:* One row per fixture, demand and seed; bold = lowest waiting in that row.  
*What it shows:* Shows how consistent the ranking is across seeds.  
*Source:* `ai/runs/eval/*/301b_final/results.csv` · *CSV:* `tables/P1_301b_per_seed.csv`

**Table 45 (P2_ippo1h_per_seed). 1-h evaluation mean waiting (s/veh) per seed, every policy**

| Fixture | Demand | Seed | Fixed-time | Webster | DQN | IPPO 30-min-trained (mean) | IPPO 30-min-trained seed 0 | IPPO 30-min-trained seed 1 | IPPO 30-min-trained seed 2 | IPPO 1-h-trained (mean) | IPPO 1-h-trained seed 0 | IPPO 1-h-trained seed 1 | IPPO 1-h-trained seed 2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| OSM | 0.7 | 1000 | 53.1 | 44.3 | 37.4 | 41.0 | 38.0 | 38.6 | 46.6 | 41.3 | 38.6 | 46.7 | 38.7 |
| OSM | 0.7 | 1001 | 48.8 | 40.4 | 36.3 | 36.0 | 36.5 | 35.9 | 35.6 | 38.2 | 37.6 | 41.9 | 35.2 |
| OSM | 0.7 | 1002 | 54.3 | 41.5 | 38.8 | 39.2 | 37.9 | 41.0 | 38.7 | 40.3 | 40.9 | 40.0 | 40.0 |
| OSM | 0.7 | 1003 | 51.6 | 44.1 | 37.2 | 37.3 | 37.9 | 37.5 | 36.5 | 36.9 | 38.0 | 36.6 | 36.0 |
| OSM | 0.7 | 1004 | 50.8 | 45.4 | 36.0 | 37.6 | 38.0 | 38.4 | 36.4 | 37.1 | 39.1 | 36.5 | 35.8 |
| OSM | 0.7 | 1005 | 50.6 | 42.9 | 38.1 | 38.7 | 38.8 | 40.2 | 37.2 | 38.2 | 39.1 | 38.1 | 37.3 |
| OSM | 0.7 | 1006 | 51.4 | 44.9 | 39.2 | 38.8 | 38.3 | 40.9 | 37.3 | 40.1 | 40.9 | 41.0 | 38.5 |
| OSM | 0.7 | 1007 | 127.7 | 131.0 | 107.8 | 108.1 | 108.5 | 108.7 | 107.0 | 114.6 | 122.0 | 111.9 | 109.9 |
| OSM | 0.7 | 1008 | 49.4 | 43.9 | 36.6 | 36.3 | 36.2 | 36.3 | 36.5 | 36.5 | 38.4 | 35.8 | 35.4 |
| OSM | 0.7 | 1009 | 49.3 | 42.2 | 35.1 | 35.3 | 35.3 | 35.8 | 34.8 | 36.4 | 36.5 | 35.3 | 37.3 |
| OSM | 1.0 | 1000 | 226.5 | 257.1 | 187.4 | 296.6 | 297.2 | 277.3 | 315.4 | 270.9 | 259.6 | 278.8 | 274.2 |
| OSM | 1.0 | 1001 | 62.4 | 130.0 | 49.0 | 152.4 | 142.3 | 159.7 | 155.1 | 142.6 | 150.5 | 143.0 | 134.5 |
| OSM | 1.0 | 1002 | 60.6 | 60.6 | 45.4 | 67.3 | 51.0 | 96.4 | 54.4 | 75.6 | 78.0 | 89.7 | 59.1 |
| OSM | 1.0 | 1003 | 68.5 | 66.3 | 44.1 | 81.7 | 53.9 | 49.9 | 141.3 | 119.1 | 151.9 | 150.8 | 54.5 |
| OSM | 1.0 | 1004 | 69.2 | 116.9 | 49.9 | 110.5 | 107.6 | 108.5 | 115.4 | 108.1 | 107.6 | 100.3 | 116.4 |
| OSM | 1.0 | 1005 | 59.6 | 60.0 | 49.3 | 71.2 | 111.6 | 53.1 | 48.7 | 51.6 | 48.8 | 52.9 | 53.0 |
| OSM | 1.0 | 1006 | 58.3 | 68.7 | 53.5 | 50.7 | 50.1 | 50.6 | 51.5 | 49.8 | 49.0 | 50.9 | 49.3 |
| OSM | 1.0 | 1007 | 64.4 | 64.5 | 51.7 | 150.2 | 128.2 | 173.4 | 148.9 | 157.0 | 148.1 | 173.3 | 149.5 |
| OSM | 1.0 | 1008 | 62.6 | 63.8 | 50.7 | 60.8 | 52.0 | 49.6 | 80.7 | 64.1 | 70.6 | 54.2 | 67.5 |
| OSM | 1.0 | 1009 | 100.8 | 148.7 | 44.9 | 131.7 | 175.5 | 56.8 | 162.9 | 77.9 | 58.2 | 121.6 | 54.0 |
| OSM | 1.5 | 1000 | 244.4 | 379.1 | 284.7 | 372.3 | 388.9 | 422.5 | 305.5 | 394.2 | 400.5 | 396.4 | 385.9 |
| OSM | 1.5 | 1001 | 481.3 | 296.8 | 366.2 | 359.2 | 404.5 | 346.0 | 327.0 | 399.9 | 354.6 | 377.9 | 467.3 |
| OSM | 1.5 | 1002 | 375.1 | 416.9 | 360.5 | 412.6 | 386.8 | 418.8 | 432.2 | 427.4 | 442.7 | 396.6 | 443.0 |
| OSM | 1.5 | 1003 | 222.3 | 490.5 | 312.4 | 295.4 | 288.3 | 335.8 | 262.0 | 311.3 | 312.4 | 275.8 | 345.9 |
| OSM | 1.5 | 1004 | 339.2 | 386.7 | 422.4 | 423.7 | 425.7 | 385.4 | 459.8 | 451.4 | 469.9 | 483.3 | 401.0 |
| OSM | 1.5 | 1005 | 318.3 | 366.0 | 498.8 | 357.9 | 343.1 | 348.6 | 382.0 | 377.4 | 374.6 | 417.0 | 340.6 |
| OSM | 1.5 | 1006 | 262.0 | 383.3 | 326.7 | 338.7 | 331.4 | 344.7 | 340.1 | 340.7 | 406.7 | 309.3 | 306.0 |
| OSM | 1.5 | 1007 | 332.9 | 359.1 | 359.2 | 394.3 | 360.3 | 454.0 | 368.7 | 393.3 | 385.2 | 448.0 | 346.5 |
| OSM | 1.5 | 1008 | 367.5 | 396.2 | 372.8 | 388.9 | 420.6 | 379.6 | 366.5 | 427.1 | 438.0 | 400.9 | 442.2 |
| OSM | 1.5 | 1009 | 442.4 | 548.1 | 481.1 | 435.0 | 454.8 | 491.1 | 359.2 | 452.4 | 380.9 | 544.5 | 431.8 |
| toy | 0.7 | 1000 | 98.5 | 14.1 | 14.0 | 15.2 | 15.0 | 15.6 | 15.0 | 14.5 | 14.4 | 14.4 | 14.7 |
| toy | 0.7 | 1001 | 95.1 | 12.6 | 13.0 | 14.9 | 15.1 | 14.8 | 14.9 | 13.7 | 13.4 | 14.2 | 13.5 |
| toy | 0.7 | 1002 | 98.0 | 14.2 | 13.7 | 14.9 | 14.8 | 14.5 | 15.3 | 14.6 | 14.8 | 14.6 | 14.5 |
| toy | 0.7 | 1003 | 95.8 | 13.8 | 13.3 | 14.8 | 14.2 | 15.5 | 14.9 | 13.6 | 14.1 | 13.6 | 13.1 |
| toy | 0.7 | 1004 | 97.2 | 15.2 | 14.0 | 15.2 | 15.5 | 14.7 | 15.5 | 14.4 | 14.7 | 14.3 | 14.3 |
| toy | 0.7 | 1005 | 97.5 | 14.6 | 13.6 | 14.7 | 14.2 | 15.2 | 14.8 | 13.8 | 13.8 | 13.4 | 14.2 |
| toy | 0.7 | 1006 | 100.1 | 14.0 | 13.6 | 14.5 | 15.1 | 14.2 | 14.2 | 13.9 | 13.9 | 13.8 | 14.1 |
| toy | 0.7 | 1007 | 94.4 | 13.5 | 13.5 | 15.1 | 14.7 | 15.9 | 14.8 | 14.2 | 14.3 | 14.1 | 14.3 |
| toy | 0.7 | 1008 | 97.2 | 13.2 | 13.6 | 14.5 | 15.6 | 13.3 | 14.6 | 14.1 | 14.0 | 13.8 | 14.3 |
| toy | 0.7 | 1009 | 101.9 | 14.3 | 13.9 | 15.2 | 15.4 | 15.4 | 14.8 | 14.6 | 14.9 | 14.4 | 14.5 |
| toy | 1.0 | 1000 | 106.6 | 16.1 | 16.7 | 17.3 | 16.7 | 18.8 | 16.4 | 16.4 | 16.8 | 16.7 | 15.8 |
| toy | 1.0 | 1001 | 101.8 | 14.2 | 16.4 | 16.4 | 16.5 | 16.8 | 16.0 | 16.2 | 16.3 | 16.4 | 15.9 |
| toy | 1.0 | 1002 | 106.0 | 15.7 | 15.8 | 16.4 | 17.3 | 16.1 | 15.8 | 15.9 | 15.8 | 16.2 | 15.7 |
| toy | 1.0 | 1003 | 106.7 | 15.6 | 16.3 | 17.0 | 16.7 | 16.8 | 17.5 | 16.3 | 16.5 | 16.6 | 15.8 |
| toy | 1.0 | 1004 | 104.8 | 15.2 | 16.3 | 16.6 | 15.8 | 17.3 | 16.6 | 16.3 | 16.3 | 16.3 | 16.2 |
| toy | 1.0 | 1005 | 105.8 | 14.6 | 15.9 | 16.0 | 15.8 | 16.4 | 15.9 | 15.8 | 15.8 | 16.1 | 15.4 |
| toy | 1.0 | 1006 | 105.6 | 15.2 | 15.8 | 16.1 | 16.1 | 16.4 | 15.7 | 15.9 | 16.1 | 15.5 | 16.0 |
| toy | 1.0 | 1007 | 105.5 | 15.8 | 16.7 | 17.5 | 18.1 | 17.9 | 16.6 | 16.8 | 17.0 | 17.1 | 16.3 |
| toy | 1.0 | 1008 | 105.9 | 15.6 | 15.9 | 17.3 | 17.2 | 17.9 | 16.7 | 16.2 | 16.4 | 16.2 | 16.0 |
| toy | 1.0 | 1009 | 103.8 | 16.5 | 15.8 | 16.7 | 17.1 | 16.5 | 16.6 | 16.3 | 16.6 | 16.5 | 15.8 |
| toy | 1.5 | 1000 | 161.1 | 26.5 | 24.9 | 26.5 | 26.1 | 27.5 | 25.9 | 27.4 | 26.6 | 29.4 | 26.2 |
| toy | 1.5 | 1001 | 158.5 | 22.2 | 23.8 | 24.1 | 23.9 | 25.1 | 23.3 | 25.6 | 24.6 | 26.5 | 25.7 |
| toy | 1.5 | 1002 | 181.4 | 26.0 | 24.3 | 26.9 | 26.4 | 28.9 | 25.3 | 27.1 | 25.7 | 29.1 | 26.7 |
| toy | 1.5 | 1003 | 145.1 | 26.6 | 23.5 | 25.3 | 25.7 | 25.7 | 24.4 | 26.8 | 24.9 | 28.8 | 26.6 |
| toy | 1.5 | 1004 | 137.1 | 24.8 | 22.5 | 24.5 | 24.0 | 25.0 | 24.6 | 26.0 | 25.0 | 27.4 | 25.5 |
| toy | 1.5 | 1005 | 139.1 | 26.5 | 23.6 | 24.5 | 23.6 | 25.4 | 24.5 | 25.6 | 23.8 | 27.7 | 25.2 |
| toy | 1.5 | 1006 | 128.8 | 25.7 | 24.3 | 25.0 | 24.7 | 25.2 | 25.1 | 25.4 | 24.0 | 27.7 | 24.6 |
| toy | 1.5 | 1007 | 162.1 | 23.3 | 25.3 | 25.8 | 25.2 | 26.8 | 25.5 | 27.7 | 26.0 | 29.2 | 28.0 |
| toy | 1.5 | 1008 | 145.7 | 24.5 | 24.0 | 25.5 | 25.2 | 25.9 | 25.4 | 27.2 | 26.2 | 28.3 | 27.3 |
| toy | 1.5 | 1009 | 142.1 | 22.9 | 23.6 | 23.5 | 22.5 | 23.9 | 24.1 | 26.6 | 23.4 | 29.9 | 26.5 |

*How to read:* One row per fixture, demand and seed; bold = lowest waiting in that row.  
*What it shows:* Shows how consistent the ranking is across seeds.  
*Source:* `ai/runs/eval/*/ippo1h_final/results.csv` · *CSV:* `tables/P2_ippo1h_per_seed.csv`

**Table 46 (P3_horizon3600_per_seed). 1-h diagnostic (301b policies, OSM 1.0) mean waiting per seed**

| Fixture | Demand | Seed | Fixed-time | IPPO seed 0 | IPPO seed 1 | IPPO seed 2 | DQN |
|---|---|---|---|---|---|---|---|
| OSM | 1.0 | 1000 | 226.5 | 297.2 | 277.3 | 315.4 | 187.4 |
| OSM | 1.0 | 1001 | 62.4 | 142.3 | 159.7 | 155.1 | 49.0 |
| OSM | 1.0 | 1002 | 60.6 | 51.0 | 96.4 | 54.4 | 45.4 |
| OSM | 1.0 | 1003 | 68.5 | 53.9 | 49.9 | 141.3 | 44.1 |
| OSM | 1.0 | 1004 | 69.2 | 107.6 | 108.5 | 115.4 | 49.9 |
| OSM | 1.0 | 1005 | 59.6 | 111.6 | 53.1 | 48.7 | 49.3 |
| OSM | 1.0 | 1006 | 58.3 | 50.1 | 50.6 | 51.5 | 53.5 |
| OSM | 1.0 | 1007 | 64.4 | 128.2 | 173.4 | 148.9 | 51.7 |
| OSM | 1.0 | 1008 | 62.6 | 52.0 | 49.6 | 80.7 | 50.7 |
| OSM | 1.0 | 1009 | 100.8 | 175.5 | 56.8 | 162.9 | 44.9 |

*How to read:* One row per fixture, demand and seed; bold = lowest waiting in that row.  
*What it shows:* Shows how consistent the ranking is across seeds.  
*Source:* `ai/runs/eval/osm_corridor/301b_horizon3600/*/results.csv` · *CSV:* `tables/P3_horizon3600_per_seed.csv`

**Table 47 (P4_302r_per_seed). 302 rerun: mean EV transit per seed and base controller (guard on)**

| Variant | Fixture | Demand | Base controller | Seed | EV mean base (s) | EV mean preempt (s) | Improvement (mean, %) |
|---|---|---|---|---|---|---|---|
| no-yield | toy | 1.0 | DQN | 1000 | 256 | 229 | 10.4 |
| no-yield | toy | 1.0 | DQN | 1001 | 238 | 223 | 6.3 |
| no-yield | toy | 1.0 | DQN | 1002 | 251 | 222 | 11.4 |
| no-yield | toy | 1.0 | DQN | 1003 | 258 | 225 | 12.7 |
| no-yield | toy | 1.0 | DQN | 1004 | 258 | 226 | 12.4 |
| no-yield | toy | 1.0 | DQN | 1005 | 244 | 208 | 14.6 |
| no-yield | toy | 1.0 | DQN | 1006 | 238 | 214 | 10.4 |
| no-yield | toy | 1.0 | DQN | 1007 | 254 | 211 | 16.8 |
| no-yield | toy | 1.0 | DQN | 1008 | 254 | 224 | 12.0 |
| no-yield | toy | 1.0 | DQN | 1009 | 238 | 222 | 6.3 |
| no-yield | toy | 1.5 | DQN | 1000 | 301 | 251 | 16.6 |
| no-yield | toy | 1.5 | DQN | 1001 | 277 | 257 | 7.1 |
| no-yield | toy | 1.5 | DQN | 1002 | 292 | 252 | 13.4 |
| no-yield | toy | 1.5 | DQN | 1003 | 283 | 242 | 14.3 |
| no-yield | toy | 1.5 | DQN | 1004 | 279 | 243 | 12.8 |
| no-yield | toy | 1.5 | DQN | 1005 | 279 | 246 | 11.7 |
| no-yield | toy | 1.5 | DQN | 1006 | 280 | 240 | 14.2 |
| no-yield | toy | 1.5 | DQN | 1007 | 307 | 247 | 19.7 |
| no-yield | toy | 1.5 | DQN | 1008 | 293 | 249 | 15.1 |
| no-yield | toy | 1.5 | DQN | 1009 | 295 | 227 | 23.0 |
| no-yield | toy | 1.0 | Fixed-time | 1000 | 458 | 237 | 48.3 |
| no-yield | toy | 1.0 | Fixed-time | 1001 | 416 | 224 | 46.2 |
| no-yield | toy | 1.0 | Fixed-time | 1002 | 445 | 229 | 48.4 |
| no-yield | toy | 1.0 | Fixed-time | 1003 | 465 | 240 | 48.4 |
| no-yield | toy | 1.0 | Fixed-time | 1004 | 456 | 229 | 49.8 |
| no-yield | toy | 1.0 | Fixed-time | 1005 | 444 | 233 | 47.5 |
| no-yield | toy | 1.0 | Fixed-time | 1006 | 442 | 235 | 46.9 |
| no-yield | toy | 1.0 | Fixed-time | 1007 | 460 | 230 | 50.0 |
| no-yield | toy | 1.0 | Fixed-time | 1008 | 435 | 237 | 45.4 |
| no-yield | toy | 1.0 | Fixed-time | 1009 | 453 | 240 | 47.0 |
| no-yield | toy | 1.5 | Fixed-time | 1000 | 699 | 337 | 51.8 |
| no-yield | toy | 1.5 | Fixed-time | 1001 | 679 | 297 | 56.2 |
| no-yield | toy | 1.5 | Fixed-time | 1002 | 716 | 303 | 57.7 |
| no-yield | toy | 1.5 | Fixed-time | 1003 | 604 | 300 | 50.3 |
| no-yield | toy | 1.5 | Fixed-time | 1004 | 582 | 308 | 47.2 |
| no-yield | toy | 1.5 | Fixed-time | 1005 | 662 | 306 | 53.8 |
| no-yield | toy | 1.5 | Fixed-time | 1006 | 547 | 290 | 47.0 |
| no-yield | toy | 1.5 | Fixed-time | 1007 | 695 | 316 | 54.6 |
| no-yield | toy | 1.5 | Fixed-time | 1008 | 673 | 317 | 52.9 |
| no-yield | toy | 1.5 | Fixed-time | 1009 | 584 | 307 | 47.4 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1000 | 270 | 224 | 17.0 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1001 | 245 | 220 | 10.6 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1002 | 256 | 222 | 13.1 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1003 | 259 | 230 | 11.5 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1004 | 250 | 218 | 12.7 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1005 | 251 | 219 | 12.5 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1006 | 240 | 213 | 11.3 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1007 | 256 | 216 | 15.8 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1008 | 251 | 229 | 8.8 |
| no-yield | toy | 1.0 | IPPO seed 0 | 1009 | 247 | 216 | 12.7 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1000 | 318 | 254 | 20.2 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1001 | 300 | 239 | 20.3 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1002 | 294 | 253 | 14.0 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1003 | 286 | 245 | 14.6 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1004 | 293 | 238 | 18.7 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1005 | 299 | 240 | 19.6 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1006 | 290 | 242 | 16.7 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1007 | 295 | 261 | 11.6 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1008 | 287 | 235 | 18.2 |
| no-yield | toy | 1.5 | IPPO seed 0 | 1009 | 298 | 246 | 17.6 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1000 | 255 | 220 | 13.9 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1001 | 250 | 214 | 14.2 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1002 | 245 | 219 | 10.7 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1003 | 272 | 228 | 16.2 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1004 | 261 | 222 | 15.0 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1005 | 236 | 219 | 7.3 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1006 | 247 | 216 | 12.4 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1007 | 230 | 209 | 9.2 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1008 | 262 | 226 | 13.9 |
| no-yield | toy | 1.0 | IPPO seed 1 | 1009 | 252 | 213 | 15.4 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1000 | 315 | 260 | 17.6 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1001 | 295 | 244 | 17.1 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1002 | 300 | 252 | 16.0 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1003 | 298 | 246 | 17.3 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1004 | 301 | 257 | 14.5 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1005 | 291 | 246 | 15.6 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1006 | 303 | 244 | 19.7 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1007 | 308 | 238 | 22.9 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1008 | 312 | 238 | 23.7 |
| no-yield | toy | 1.5 | IPPO seed 1 | 1009 | 298 | 238 | 19.9 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1000 | 244 | 236 | 3.2 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1001 | 240 | 219 | 9.0 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1002 | 256 | 214 | 16.4 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1003 | 263 | 221 | 15.9 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1004 | 245 | 225 | 8.0 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1005 | 248 | 214 | 13.7 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1006 | 243 | 217 | 10.7 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1007 | 248 | 220 | 11.4 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1008 | 241 | 220 | 8.7 |
| no-yield | toy | 1.0 | IPPO seed 2 | 1009 | 252 | 213 | 15.7 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1000 | 310 | 244 | 21.3 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1001 | 292 | 239 | 18.1 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1002 | 292 | 243 | 16.7 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1003 | 305 | 246 | 19.3 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1004 | 294 | 243 | 17.1 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1005 | 294 | 252 | 14.3 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1006 | 275 | 247 | 10.4 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1007 | 301 | 252 | 16.3 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1008 | 297 | 242 | 18.7 |
| no-yield | toy | 1.5 | IPPO seed 2 | 1009 | 300 | 242 | 19.4 |
| no-yield | OSM | 1.0 | DQN | 1000 | 496 | 382 | 23.1 |
| no-yield | OSM | 1.0 | DQN | 1001 | 997 | 955 | 4.2 |
| no-yield | OSM | 1.0 | DQN | 1002 | 460 | 394 | 14.4 |
| no-yield | OSM | 1.0 | DQN | 1003 | 441 | 386 | 12.5 |
| no-yield | OSM | 1.0 | DQN | 1004 | 980 | 790 | 19.4 |
| no-yield | OSM | 1.0 | DQN | 1005 | 429 | 377 | 12.1 |
| no-yield | OSM | 1.0 | DQN | 1006 | 427 | 358 | 16.3 |
| no-yield | OSM | 1.0 | DQN | 1007 | 446 | 367 | 17.6 |
| no-yield | OSM | 1.0 | DQN | 1008 | 439 | 391 | 11.0 |
| no-yield | OSM | 1.0 | DQN | 1009 | 441 | 367 | 16.7 |
| no-yield | OSM | 1.0 | Fixed-time | 1000 | 425 | 397 | 6.6 |
| no-yield | OSM | 1.0 | Fixed-time | 1001 | 455 | 971 | -113.2 |
| no-yield | OSM | 1.0 | Fixed-time | 1002 | 480 | 407 | 15.4 |
| no-yield | OSM | 1.0 | Fixed-time | 1003 | 466 | 404 | 13.4 |
| no-yield | OSM | 1.0 | Fixed-time | 1004 | 490 | 799 | -63.1 |
| no-yield | OSM | 1.0 | Fixed-time | 1005 | 428 | 403 | 5.9 |
| no-yield | OSM | 1.0 | Fixed-time | 1006 | 434 | 414 | 4.6 |
| no-yield | OSM | 1.0 | Fixed-time | 1007 | 484 | 1466 | -202.9 |
| no-yield | OSM | 1.0 | Fixed-time | 1008 | 434 | 394 | 9.1 |
| no-yield | OSM | 1.0 | Fixed-time | 1009 | 410 | 371 | 9.5 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1000 | 1388 | 403 | 71.0 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1001 | 1425 | 392 | 72.5 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1002 | 901 | 393 | 56.4 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1003 | 1404 | 394 | 71.9 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1004 | 999 | 784 | 21.5 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1005 | 526 | 380 | 27.8 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1006 | 485 | 365 | 24.7 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1007 | 1391 | 404 | 71.0 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1008 | 673 | 402 | 40.3 |
| no-yield | OSM | 1.0 | IPPO seed 0 | 1009 | 1661 | 373 | 77.5 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1000 | 1378 | 1369 | 0.7 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1001 | 1380 | 402 | 70.9 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1002 | 1419 | 404 | 71.5 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1003 | 496 | 396 | 20.2 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1004 | 1020 | 430 | 57.8 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1005 | 516 | 390 | 24.3 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1006 | 476 | 364 | 23.4 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1007 | 1404 | 367 | 73.8 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1008 | 739 | 364 | 50.8 |
| no-yield | OSM | 1.0 | IPPO seed 1 | 1009 | 542 | 380 | 30.0 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1000 | 1442 | 1294 | 10.3 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1001 | 1221 | 408 | 66.6 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1002 | 1409 | 430 | 69.5 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1003 | 1354 | 388 | 71.3 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1004 | 908 | 806 | 11.2 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1005 | 1342 | 391 | 70.8 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1006 | 462 | 376 | 18.7 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1007 | 1635 | 393 | 76.0 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1008 | 724 | 399 | 44.9 |
| no-yield | OSM | 1.0 | IPPO seed 2 | 1009 | 500 | 370 | 26.0 |
| yield | toy | 1.0 | DQN | 1000 | 242 | 223 | 8.0 |
| yield | toy | 1.0 | DQN | 1001 | 241 | 224 | 6.8 |
| yield | toy | 1.0 | DQN | 1002 | 245 | 222 | 9.5 |
| yield | toy | 1.0 | DQN | 1003 | 240 | 221 | 8.0 |
| yield | toy | 1.0 | DQN | 1004 | 248 | 223 | 10.1 |
| yield | toy | 1.0 | DQN | 1005 | 237 | 216 | 8.6 |
| yield | toy | 1.0 | DQN | 1006 | 229 | 218 | 5.0 |
| yield | toy | 1.0 | DQN | 1007 | 222 | 210 | 5.6 |
| yield | toy | 1.0 | DQN | 1008 | 241 | 230 | 4.7 |
| yield | toy | 1.0 | DQN | 1009 | 234 | 215 | 8.0 |
| yield | toy | 1.5 | DQN | 1000 | 294 | 256 | 12.6 |
| yield | toy | 1.5 | DQN | 1001 | 290 | 246 | 15.1 |
| yield | toy | 1.5 | DQN | 1002 | 293 | 253 | 13.6 |
| yield | toy | 1.5 | DQN | 1003 | 281 | 238 | 15.6 |
| yield | toy | 1.5 | DQN | 1004 | 276 | 244 | 11.6 |
| yield | toy | 1.5 | DQN | 1005 | 278 | 245 | 11.9 |
| yield | toy | 1.5 | DQN | 1006 | 287 | 236 | 17.7 |
| yield | toy | 1.5 | DQN | 1007 | 342 | 245 | 28.3 |
| yield | toy | 1.5 | DQN | 1008 | 274 | 241 | 11.8 |
| yield | toy | 1.5 | DQN | 1009 | 276 | 240 | 13.0 |
| yield | toy | 1.0 | Fixed-time | 1000 | 447 | 233 | 47.8 |
| yield | toy | 1.0 | Fixed-time | 1001 | 414 | 223 | 46.2 |
| yield | toy | 1.0 | Fixed-time | 1002 | 445 | 234 | 47.5 |
| yield | toy | 1.0 | Fixed-time | 1003 | 474 | 234 | 50.6 |
| yield | toy | 1.0 | Fixed-time | 1004 | 463 | 231 | 50.2 |
| yield | toy | 1.0 | Fixed-time | 1005 | 422 | 230 | 45.6 |
| yield | toy | 1.0 | Fixed-time | 1006 | 433 | 229 | 47.1 |
| yield | toy | 1.0 | Fixed-time | 1007 | 411 | 233 | 43.3 |
| yield | toy | 1.0 | Fixed-time | 1008 | 424 | 228 | 46.1 |
| yield | toy | 1.0 | Fixed-time | 1009 | 443 | 220 | 50.4 |
| yield | toy | 1.5 | Fixed-time | 1000 | 657 | 311 | 52.7 |
| yield | toy | 1.5 | Fixed-time | 1001 | 782 | 283 | 63.8 |
| yield | toy | 1.5 | Fixed-time | 1002 | 634 | 310 | 51.1 |
| yield | toy | 1.5 | Fixed-time | 1003 | 630 | 307 | 51.3 |
| yield | toy | 1.5 | Fixed-time | 1004 | 642 | 301 | 53.2 |
| yield | toy | 1.5 | Fixed-time | 1005 | 555 | 288 | 48.2 |
| yield | toy | 1.5 | Fixed-time | 1006 | 572 | 283 | 50.5 |
| yield | toy | 1.5 | Fixed-time | 1007 | 688 | 302 | 56.0 |
| yield | toy | 1.5 | Fixed-time | 1008 | 617 | 304 | 50.7 |
| yield | toy | 1.5 | Fixed-time | 1009 | 704 | 300 | 57.3 |
| yield | toy | 1.0 | IPPO seed 0 | 1000 | 257 | 217 | 15.6 |
| yield | toy | 1.0 | IPPO seed 0 | 1001 | 224 | 220 | 2.1 |
| yield | toy | 1.0 | IPPO seed 0 | 1002 | 243 | 219 | 9.9 |
| yield | toy | 1.0 | IPPO seed 0 | 1003 | 250 | 227 | 9.2 |
| yield | toy | 1.0 | IPPO seed 0 | 1004 | 254 | 224 | 12.1 |
| yield | toy | 1.0 | IPPO seed 0 | 1005 | 244 | 219 | 10.5 |
| yield | toy | 1.0 | IPPO seed 0 | 1006 | 247 | 216 | 12.5 |
| yield | toy | 1.0 | IPPO seed 0 | 1007 | 234 | 208 | 11.1 |
| yield | toy | 1.0 | IPPO seed 0 | 1008 | 232 | 231 | 0.2 |
| yield | toy | 1.0 | IPPO seed 0 | 1009 | 252 | 226 | 10.1 |
| yield | toy | 1.5 | IPPO seed 0 | 1000 | 301 | 255 | 15.1 |
| yield | toy | 1.5 | IPPO seed 0 | 1001 | 286 | 245 | 14.3 |
| yield | toy | 1.5 | IPPO seed 0 | 1002 | 292 | 245 | 16.0 |
| yield | toy | 1.5 | IPPO seed 0 | 1003 | 300 | 251 | 16.1 |
| yield | toy | 1.5 | IPPO seed 0 | 1004 | 316 | 246 | 22.3 |
| yield | toy | 1.5 | IPPO seed 0 | 1005 | 279 | 248 | 11.0 |
| yield | toy | 1.5 | IPPO seed 0 | 1006 | 286 | 245 | 14.3 |
| yield | toy | 1.5 | IPPO seed 0 | 1007 | 312 | 249 | 20.3 |
| yield | toy | 1.5 | IPPO seed 0 | 1008 | 284 | 241 | 15.3 |
| yield | toy | 1.5 | IPPO seed 0 | 1009 | 321 | 247 | 23.1 |
| yield | toy | 1.0 | IPPO seed 1 | 1000 | 248 | 222 | 10.3 |
| yield | toy | 1.0 | IPPO seed 1 | 1001 | 232 | 214 | 7.8 |
| yield | toy | 1.0 | IPPO seed 1 | 1002 | 242 | 218 | 9.9 |
| yield | toy | 1.0 | IPPO seed 1 | 1003 | 252 | 231 | 8.3 |
| yield | toy | 1.0 | IPPO seed 1 | 1004 | 305 | 232 | 23.8 |
| yield | toy | 1.0 | IPPO seed 1 | 1005 | 230 | 218 | 5.1 |
| yield | toy | 1.0 | IPPO seed 1 | 1006 | 237 | 217 | 8.2 |
| yield | toy | 1.0 | IPPO seed 1 | 1007 | 224 | 202 | 9.9 |
| yield | toy | 1.0 | IPPO seed 1 | 1008 | 254 | 229 | 9.6 |
| yield | toy | 1.0 | IPPO seed 1 | 1009 | 240 | 217 | 9.6 |
| yield | toy | 1.5 | IPPO seed 1 | 1000 | 305 | 264 | 13.7 |
| yield | toy | 1.5 | IPPO seed 1 | 1001 | 281 | 245 | 12.7 |
| yield | toy | 1.5 | IPPO seed 1 | 1002 | 314 | 245 | 21.9 |
| yield | toy | 1.5 | IPPO seed 1 | 1003 | 299 | 252 | 16.0 |
| yield | toy | 1.5 | IPPO seed 1 | 1004 | 293 | 251 | 14.1 |
| yield | toy | 1.5 | IPPO seed 1 | 1005 | 284 | 236 | 16.9 |
| yield | toy | 1.5 | IPPO seed 1 | 1006 | 302 | 236 | 21.7 |
| yield | toy | 1.5 | IPPO seed 1 | 1007 | 312 | 250 | 19.8 |
| yield | toy | 1.5 | IPPO seed 1 | 1008 | 293 | 241 | 17.6 |
| yield | toy | 1.5 | IPPO seed 1 | 1009 | 288 | 240 | 16.8 |
| yield | toy | 1.0 | IPPO seed 2 | 1000 | 255 | 224 | 12.2 |
| yield | toy | 1.0 | IPPO seed 2 | 1001 | 219 | 212 | 3.5 |
| yield | toy | 1.0 | IPPO seed 2 | 1002 | 242 | 218 | 9.9 |
| yield | toy | 1.0 | IPPO seed 2 | 1003 | 251 | 226 | 9.7 |
| yield | toy | 1.0 | IPPO seed 2 | 1004 | 241 | 264 | -9.6 |
| yield | toy | 1.0 | IPPO seed 2 | 1005 | 247 | 218 | 11.5 |
| yield | toy | 1.0 | IPPO seed 2 | 1006 | 237 | 217 | 8.3 |
| yield | toy | 1.0 | IPPO seed 2 | 1007 | 288 | 212 | 26.3 |
| yield | toy | 1.0 | IPPO seed 2 | 1008 | 249 | 214 | 14.0 |
| yield | toy | 1.0 | IPPO seed 2 | 1009 | 229 | 210 | 8.0 |
| yield | toy | 1.5 | IPPO seed 2 | 1000 | 288 | 246 | 14.8 |
| yield | toy | 1.5 | IPPO seed 2 | 1001 | 298 | 247 | 17.2 |
| yield | toy | 1.5 | IPPO seed 2 | 1002 | 296 | 243 | 18.0 |
| yield | toy | 1.5 | IPPO seed 2 | 1003 | 290 | 241 | 16.7 |
| yield | toy | 1.5 | IPPO seed 2 | 1004 | 313 | 252 | 19.4 |
| yield | toy | 1.5 | IPPO seed 2 | 1005 | 290 | 296 | -2.0 |
| yield | toy | 1.5 | IPPO seed 2 | 1006 | 378 | 245 | 35.2 |
| yield | toy | 1.5 | IPPO seed 2 | 1007 | 303 | 283 | 6.4 |
| yield | toy | 1.5 | IPPO seed 2 | 1008 | 288 | 245 | 15.0 |
| yield | toy | 1.5 | IPPO seed 2 | 1009 | 294 | 234 | 20.4 |
| yield | OSM | 1.0 | DQN | 1000 | 1232 | 364 | 70.4 |
| yield | OSM | 1.0 | DQN | 1001 | 402 | 348 | 13.6 |
| yield | OSM | 1.0 | DQN | 1002 | 405 | 716 | -76.9 |
| yield | OSM | 1.0 | DQN | 1003 | 940 | 358 | 61.9 |
| yield | OSM | 1.0 | DQN | 1004 | 808 | 367 | 54.5 |
| yield | OSM | 1.0 | DQN | 1005 | 1338 | 329 | 75.4 |
| yield | OSM | 1.0 | DQN | 1006 | 384 | 354 | 7.7 |
| yield | OSM | 1.0 | DQN | 1007 | 555 | 1367 | -146.3 |
| yield | OSM | 1.0 | DQN | 1008 | 1668 | 352 | 78.9 |
| yield | OSM | 1.0 | DQN | 1009 | 395 | 336 | 15.0 |
| yield | OSM | 1.0 | Fixed-time | 1000 | 462 | 392 | 15.0 |
| yield | OSM | 1.0 | Fixed-time | 1001 | 424 | 855 | -101.8 |
| yield | OSM | 1.0 | Fixed-time | 1002 | 406 | 420 | -3.4 |
| yield | OSM | 1.0 | Fixed-time | 1003 | 1017 | 383 | 62.4 |
| yield | OSM | 1.0 | Fixed-time | 1004 | 1006 | 713 | 29.1 |
| yield | OSM | 1.0 | Fixed-time | 1006 | 390 | 346 | 11.3 |
| yield | OSM | 1.0 | Fixed-time | 1007 | 418 | 354 | 15.3 |
| yield | OSM | 1.0 | Fixed-time | 1008 | 427 | 426 | 0.4 |
| yield | OSM | 1.0 | Fixed-time | 1009 | 387 | 394 | -1.9 |
| yield | OSM | 1.0 | IPPO seed 0 | 1000 | 1329 | 378 | 71.5 |
| yield | OSM | 1.0 | IPPO seed 0 | 1001 | 1129 | 969 | 14.1 |
| yield | OSM | 1.0 | IPPO seed 0 | 1002 | 650 | 378 | 41.8 |
| yield | OSM | 1.0 | IPPO seed 0 | 1003 | 438 | 350 | 20.0 |
| yield | OSM | 1.0 | IPPO seed 0 | 1004 | 869 | 534 | 38.5 |
| yield | OSM | 1.0 | IPPO seed 0 | 1005 | 551 | 348 | 36.8 |
| yield | OSM | 1.0 | IPPO seed 0 | 1006 | 404 | 362 | 10.5 |
| yield | OSM | 1.0 | IPPO seed 0 | 1007 | 1559 | 388 | 75.1 |
| yield | OSM | 1.0 | IPPO seed 0 | 1008 | 677 | 362 | 46.6 |
| yield | OSM | 1.0 | IPPO seed 0 | 1009 | 1887 | 404 | 78.6 |
| yield | OSM | 1.0 | IPPO seed 1 | 1000 | 1247 | 368 | 70.5 |
| yield | OSM | 1.0 | IPPO seed 1 | 1001 | 1409 | 1744 | -23.8 |
| yield | OSM | 1.0 | IPPO seed 1 | 1002 | 1276 | 366 | 71.3 |
| yield | OSM | 1.0 | IPPO seed 1 | 1003 | 1426 | 1540 | -8.0 |
| yield | OSM | 1.0 | IPPO seed 1 | 1004 | 804 | 769 | 4.4 |
| yield | OSM | 1.0 | IPPO seed 1 | 1005 | 1322 | 336 | 74.6 |
| yield | OSM | 1.0 | IPPO seed 1 | 1006 | 958 | 320 | 66.5 |
| yield | OSM | 1.0 | IPPO seed 1 | 1007 | 1332 | 494 | 62.9 |
| yield | OSM | 1.0 | IPPO seed 1 | 1008 | 642 | 338 | 47.3 |
| yield | OSM | 1.0 | IPPO seed 1 | 1009 | 419 | 343 | 18.1 |
| yield | OSM | 1.0 | IPPO seed 2 | 1000 | 1015 | 1229 | -21.0 |
| yield | OSM | 1.0 | IPPO seed 2 | 1001 | 1160 | 760 | 34.5 |
| yield | OSM | 1.0 | IPPO seed 2 | 1002 | 1420 | 373 | 73.7 |
| yield | OSM | 1.0 | IPPO seed 2 | 1003 | 1142 | 353 | 69.1 |
| yield | OSM | 1.0 | IPPO seed 2 | 1004 | 848 | 371 | 56.3 |
| yield | OSM | 1.0 | IPPO seed 2 | 1005 | 1177 | 360 | 69.4 |
| yield | OSM | 1.0 | IPPO seed 2 | 1006 | 381 | 334 | 12.3 |
| yield | OSM | 1.0 | IPPO seed 2 | 1007 | 1321 | 376 | 71.5 |
| yield | OSM | 1.0 | IPPO seed 2 | 1009 | 1267 | 332 | 73.8 |

*How to read:* Mean over the 10 EVs of a run; improvement per seed = 1 − preempt / base.  
*What it shows:* These per-seed pairs are what the Wilcoxon test in Tables C2 uses.  
*Source:* `ai/runs/emergency/*/302r_*/final/ev_trips.csv` · *CSV:* `tables/P4_302r_per_seed.csv`

**Table 48 (P5_v1_per_seed). v1 mean waiting (s/veh) per seed, every policy**

| Demand | Seed | Fixed-time | Webster | IPPO seed 0 | IPPO seed 1 | IPPO seed 2 | IPPO (mean of 3 seeds) | DQN seed 0 | DQN seed 1 | DQN seed 2 | DQN (mean of 3 seeds) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.7 | 1000 | 42.7 | 29.5 | 26.9 | 27.1 | 26.7 | 26.9 | 25.1 | 25.4 | 26.8 | 25.8 |
| 0.7 | 1001 | 38.3 | 26.8 | 25.1 | 25.1 | 24.5 | 24.9 | 23.9 | 23.2 | 25.7 | 24.2 |
| 0.7 | 1002 | 39.8 | 28.1 | 26.4 | 25.4 | 26.0 | 25.9 | 24.4 | 24.2 | 26.5 | 25.0 |
| 0.7 | 1003 | 41.2 | 28.0 | 26.0 | 25.2 | 25.4 | 25.6 | 24.5 | 24.6 | 26.2 | 25.1 |
| 0.7 | 1004 | 40.1 | 26.9 | 24.6 | 24.1 | 24.1 | 24.3 | 23.1 | 22.9 | 24.9 | 23.6 |
| 0.7 | 1005 | 40.0 | 27.0 | 25.4 | 25.2 | 24.8 | 25.1 | 24.1 | 23.8 | 26.4 | 24.7 |
| 0.7 | 1006 | 39.3 | 26.8 | 25.0 | 24.8 | 24.8 | 24.9 | 24.1 | 23.7 | 25.7 | 24.5 |
| 0.7 | 1007 | 42.0 | 29.6 | 27.0 | 26.4 | 26.2 | 26.5 | 25.0 | 25.8 | 27.4 | 26.0 |
| 0.7 | 1008 | 40.7 | 27.5 | 26.0 | 25.1 | 25.0 | 25.3 | 23.5 | 23.5 | 25.6 | 24.2 |
| 0.7 | 1009 | 40.7 | 27.9 | 25.9 | 25.0 | 25.4 | 25.4 | 24.1 | 24.1 | 25.6 | 24.6 |
| 1.0 | 1000 | 50.4 | 39.2 | 30.9 | 30.8 | 31.7 | 31.1 | 30.0 | 30.0 | 30.8 | 30.3 |
| 1.0 | 1001 | 47.3 | 33.7 | 28.9 | 29.7 | 30.3 | 29.7 | 28.5 | 27.5 | 28.8 | 28.3 |
| 1.0 | 1002 | 43.5 | 32.4 | 27.6 | 28.7 | 29.4 | 28.5 | 27.7 | 27.0 | 28.8 | 27.8 |
| 1.0 | 1003 | 45.7 | 33.3 | 29.1 | 28.2 | 28.7 | 28.7 | 27.1 | 27.6 | 28.4 | 27.7 |
| 1.0 | 1004 | 45.4 | 34.4 | 28.9 | 28.2 | 29.0 | 28.7 | 27.6 | 27.4 | 28.6 | 27.9 |
| 1.0 | 1005 | 45.9 | 32.8 | 28.5 | 29.2 | 28.4 | 28.7 | 27.3 | 27.8 | 28.5 | 27.8 |
| 1.0 | 1006 | 43.5 | 31.3 | 28.1 | 28.2 | 28.1 | 28.1 | 27.1 | 27.0 | 28.4 | 27.5 |
| 1.0 | 1007 | 46.5 | 32.8 | 30.2 | 29.4 | 29.1 | 29.6 | 28.9 | 28.6 | 29.2 | 28.9 |
| 1.0 | 1008 | 46.7 | 35.4 | 29.5 | 29.1 | 29.4 | 29.3 | 27.9 | 28.4 | 28.3 | 28.2 |
| 1.0 | 1009 | 46.8 | 33.8 | 29.5 | 29.2 | 29.5 | 29.4 | 28.1 | 27.2 | 28.9 | 28.1 |
| 1.5 | 1000 | 106.7 | 113.4 | 48.2 | 48.6 | 49.7 | 48.8 | 43.7 | 44.6 | 48.5 | 45.6 |
| 1.5 | 1001 | 68.9 | 79.1 | 45.6 | 46.2 | 45.7 | 45.8 | 43.4 | 43.7 | 42.4 | 43.2 |
| 1.5 | 1002 | 78.8 | 83.8 | 48.2 | 51.1 | 46.8 | 48.7 | 44.3 | 49.2 | 44.7 | 46.1 |
| 1.5 | 1003 | 88.6 | 100.5 | 47.6 | 45.6 | 45.8 | 46.4 | 44.7 | 45.2 | 45.1 | 45.0 |
| 1.5 | 1004 | 76.2 | 95.5 | 43.7 | 42.4 | 42.3 | 42.8 | 40.7 | 40.2 | 41.4 | 40.8 |
| 1.5 | 1005 | 77.9 | 80.5 | 48.1 | 48.4 | 48.3 | 48.3 | 45.1 | 46.1 | 43.3 | 44.8 |
| 1.5 | 1006 | 86.9 | 90.9 | 46.8 | 47.5 | 47.2 | 47.2 | 44.3 | 44.1 | 44.2 | 44.2 |
| 1.5 | 1007 | 87.5 | 90.0 | 50.5 | 50.5 | 49.3 | 50.1 | 45.8 | 45.5 | 47.3 | 46.2 |
| 1.5 | 1008 | 94.9 | 112.2 | 46.2 | 46.0 | 46.3 | 46.2 | 42.7 | 43.1 | 43.6 | 43.1 |
| 1.5 | 1009 | 87.6 | 89.1 | 46.5 | 47.7 | 46.2 | 46.8 | 43.8 | 42.7 | 43.2 | 43.2 |

*How to read:* One row per demand and seed; bold = lowest waiting in that row.  
*What it shows:* All three training seeds of IPPO and DQN behave alike.  
*Source:* `ai/runs/eval/osm_corridor_v1/v1six_final/results.csv` · *CSV:* `tables/P5_v1_per_seed.csv`
