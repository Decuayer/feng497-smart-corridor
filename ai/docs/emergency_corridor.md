# Proactive emergency green corridor (TASK-302)

> **Status: PARTIALLY MET** (accepted as such).
>
> - The ≥ 50 % target is defined against today's system (fixed-time). It is met at peak demand (toy 1.5: 50.7 %; 53.0 % with drivers yielding) and borderline at normal demand (48.6–48.8 %).
> - Against a learned controller, ≥ 50 % is unreachable on this fixture: the physical ceiling is about 31 % (28 % with yielding).
> 
> - The ≥ 50 % EV transit-time target is met **only on the toy corridor at peak demand (scale 1.5) against fixed-time** (50.7 %). This is **not** a general outcome.
> - **Against MARL** the improvement is bounded by a physical ceiling of about **26 % at scale 1.0**: EVs obey signals and other drivers do not yield, so a preempted EV still follows cars (empty-corridor EV time 178 s vs MARL baseline 241 s).
> - **OSM placeholder results are not final.** With fixed-time base control, preemption gridlocked 2 of 10 seeds. The placeholder's fixed-time baseline is near saturation.
> - Open MUST tasks:
>   - [#4](https://github.com/Decuayer/feng497-smart-corridor/issues/4): spillback-aware activation, required before the final evaluation on the real digital twin;
>   - [#5](https://github.com/Decuayer/feng497-smart-corridor/issues/5): rerun with drivers yielding (SUMO `bluelight`) and report both variants. This decides whether 50 % is reachable at all.
> - Safety acceptance met: 0 violations and 0 drift in all 240 runs.

*Module:* `ai/src/corridor_ai/emergency/` · *Owner:* Demir Cücü

When an emergency vehicle (EV; ambulance or fire truck) requests priority, the system pre-clears not only the intersection the EV is approaching, but also **the next two intersections on its route**. This forms a green wave that flushes queues ahead of the vehicle ("zipper" clearance). After the EV has passed, control returns to the normal controller (fixed-time, Webster or MARL) without violating any signal safety limit.

The algorithm sits on top of the safety-constrained signal layer (`signal_control.md`). It only *requests* phases. The PhaseMachine still enforces min green 10 s, max green 60 s, yellow 3 s and all-red 1 s, and the independent SafetyMonitor checks every run.

## 1. Inputs

| Source | How | Contract |
|---|---|---|
| Simulation | SUMO vehicles of vType `emergency` (ambulance) or `firebrigade` (fire truck), detected on departure | `emergency_request` built with `source: simulation`, `auth.method: simulation` |
| V2I → backend → ai | `PreemptionManager.submit_message(msg)`. The message must validate against the schema and be verified by the backend (`auth.verified = true`); unverified requests are rejected and logged. In simulation the message must name the vehicle (`sim.sumo_vehicle_id`) | `emergency_request` (DRAFT) |

`request_type: cancel` ends the preemption for that request.

## 2. Algorithm

```mermaid
flowchart LR
  A[EV detected /<br/>request accepted] --> B[Route look-ahead:<br/>ordered agent intersections<br/>+ serving phase per movement]
  B --> C[Every second: distance and ETA<br/>to each upcoming stop line]
  C --> D{For current + next 2:<br/>ETA_opt ≤ T_flush + T_switch + margin?}
  D -- yes --> E[Activate preemption<br/>(arbitration: priority, then ETA)]
  E --> F[Request serving phase every second<br/>PhaseMachine enforces limits;<br/>reservice if hold would exceed 60 s]
  F --> G{EV passed the light?}
  G -- yes --> H[Release → base controller resumes<br/>from the current safe state]
  D -- no --> C
```

### 2.1 Route look-ahead (`emergency/network.py`)

The EV's route (a list of edges) is scanned for **movements** (incoming edge → outgoing edge) through *agent* intersections. For each movement we know:
- the controlling light and its link indices;
- the approach lanes;
- the **serving phases**: green phases in which the movement has priority green `G` (permissive `g` only if no `G` phase exists).

Only the first **1 + lookahead = 3** unpassed agent intersections are candidates (`emergency.lookahead: 2`).

### 2.2 ETA per intersection

With d = distance along the route to the stop line, and EV desired speed = speed limit × speedFactor (1.3):

$$\text{ETA}_\text{opt} = \sum_{\text{edges to stop line}} \frac{\ell_e}{v_e^{\max}\cdot 1.3}, \qquad
\text{ETA}_\text{nom} = \max\!\Big(\text{ETA}_\text{opt},\ \frac{d}{\max(\bar v_\text{EMA},\ 0.6\, v^{\max}\cdot 1.3)}\Big)$$

The optimistic ETA is used to decide *when to start* clearing, so it errs towards starting early. The nominal ETA ranks competing EVs and decides how long a green will be held.

### 2.3 Queue-flush lead time and activation

A light is pre-cleared as soon as

$$\text{ETA}_\text{opt} \le T_\text{flush} + T_\text{switch} + \text{margin}, \qquad
T_\text{flush} = t_\text{startup} + n\cdot h_\text{sat}\;(\text{0 if } n = 0)$$

| Parameter | Value | Status |
|---|---|---|
| n | Largest number of vehicles **between the EV and the stop line on one approach lane** (`flush_count: vehicles_ahead`). The moving platoon in front of the EV must clear as well as the standing queue. `halted` counts only the queue | — |
| Start-up lost time t_startup | 2 s | ASSUMPTION |
| Saturation headway h_sat | 2 s/veh | ASSUMPTION |
| Margin | 3 s | ASSUMPTION |
| T_switch | Time until a serving phase can show green **under the safety limits**: 0 if it is already green; otherwise remaining min green + 3 s yellow + 1 s all-red, or the remainder of a running transition (`time_to_green`) | — |

Because downstream intersections have longer ETAs, they are triggered when *their own* flush time requires it. The result is a green wave that flushes intersection *k+2* early enough for the platoon released at *k* and *k+1*.

**Design choice from diagnosis.** A first version counted only halted vehicles. On the debugging seeds (2000–2001, never used for acceptance), most remaining EV stops (53 of 86) happened with the light already **green**, inside a queue that had not finished discharging. Counting the whole platoon ahead of the EV removed most of them. That raised the EV improvement on the debugging seeds from 44 → 49 % (scale 1.0) and 47 → 52 % (scale 1.5).

### 2.4 Arbitration over the base controller

- There is at most one active preemption per light. Candidates from all EVs are ranked by (priority, nominal ETA).
- A running preemption is displaced only by a **strictly higher** priority, so two equal-priority EVs never make a light flip back and forth.
- For a preempted light, the preemption request **overrides** the base controller every second:
  - fixed-time and Webster plans are simply overridden;
  - in the MARL environment, the agent's action mask becomes KEEP-only and `infos[agent]["preempted"] = True`. TASK-301b excludes these transitions from the PPO update.
- Lights that are not on the EV's route keep their normal control.
- By default the green wave uses the lights the base controller drives (`env.control_mode`; `emergency.preempt_lights: controlled`). With `preempt_lights: corridor` the base controller keeps its six lights, and every light on the EV route can be pre-cleared; the lights outside the six run their fixed-time plan between preemptions. The matched baseline is then the same as in `six`, so the difference between the two is the effect of the longer green wave alone.
- In the v0 results only the six pilot (agent) intersections are preempted. On the OSM corridor the route also crosses four background lights. They keep their fixed-time plan in both runs (with and without preemption) and limit the achievable improvement there.

### 2.5 Phase scheduling under the safety limits

- The serving phase is requested every second. The PhaseMachine never truncates a green below 10 s and always inserts 3 s yellow + 1 s all-red.
- **Max green (60 s)** still applies while preempted. If holding the serving green would exceed 60 s before the EV arrives, the light **re-services** the other phases (min green) and comes back. This happens only if even the optimistic ETA leaves time for that (`min green + 2·(yellow + all-red) + margin + T_flush`), so the EV does not meet the re-serviced phase. Otherwise the machine's forced switch at 60 s still applies and the serving phase is requested again right afterwards.

### 2.6 Hold budget

A pre-clear that has been held for `max_hold_s` = 90 s (ASSUMPTION) without the EV passing is released with reason `hold_timeout`. That EV/intersection pair may then only re-activate when its **nominal** ETA (observed speed) meets the trigger, not its optimistic one.

**Why.** On the OSM placeholder corridor the KPI route crosses four non-preempted background lights. EVs can be stuck there or in congestion while downstream agent lights keep holding the corridor green on the optimistic ETA. Holds of 100–206 s were observed. Cross streets then starved, spillback blocked the corridor, and the network gridlocked. On 20 OSM debugging seeds (2000–2019) the budget removed one of the two preemption-induced gridlocks. A third gridlocking seed also gridlocks without any preemption, i.e. the placeholder scenario itself is overloaded under fixed-time. On the toy corridor the budget changed nothing. See *Limitations*.

### 2.7 Spillback guard (issue #4): experimental, off by default

> **Status:** `emergency.spillback_guard: false` (default). The guard removed the preemption-induced gridlocks on the debug seeds but **not on the held-out seeds**, so it ships off and stays available as an option. #4 is deferred until the real network and calibrated demand are available. It must be solved before any real-network claim.

A lane is **jammed** when its halted vehicles reach `spillback_jam_frac` = 0.8 of its storage capacity (lane length / 7.5 m per vehicle; both ASSUMPTIONS).

- **Cross-street rule.** While a light is held for an EV, if any of its approach lanes outside the EV's movement is jammed, the hold budget shrinks from 90 s to `spillback_hold_s` = 30 s. The release reason is `spillback_cross`.
- **After such a release**, the EV/intersection pair re-activates only on the nominal ETA, and only while the cross street is no longer jammed.
- **Exit-jam rule (`spillback_exit`, default `none`).** This optional rule would not pre-clear, and would release, a light whose exit edge on the EV's route is jammed. Tested on the debug seeds:
  - `all` caused a new gridlock (seed 2018). The EV waited at red behind a full exit while the extra cross-street green kept the exit full.
  - `lookahead` (only lights after the EV's next one) never triggered.
  - So only the cross-street rule is used.

**Effect on the OSM debug seeds 2000–2019, fixed-time base control** (seeds never used for acceptance):

| Variant | Gridlocked runs: base / preempt (preemption-induced) | EV improvement (median) | Non-EV travel Δ |
|---|---|---|---|
| No guard (302 as merged) | 2 / 2 (1: seed 2017) | 14.6 % | +5.5 % |
| Guard with exit rule `all` | 2 / 3 (1: seed 2018) | 11.7 % | +3.7 % |
| **Guard, cross-street rule only (default)** | 2 / 1 (**0**) | 12.2 % | **+2.0 %** |

- Seeds 2009 and 2019 gridlock even without preemption: the placeholder scenario is overloaded under fixed-time.
- With the guard, preemption avoids the 2009 gridlock.
- On `toy_corridor` (debug seeds, scales 1.0 and 1.5) the guard never triggered, and the results are identical with and without it.

**Held-out check (seeds 1000–1009): not met.** OSM, fixed-time base control:

| Variant | EV improvement (median) | Gridlocked runs: base / preempt (induced) | Non-EV travel Δ |
|---|---|---|---|
| Guard off | 12.2 % | 0 / 2 (2: seeds 1002, 1004) | +10.8 % |
| Guard on | 10.3 % | 0 / 3 (3: seeds 1001, 1004, 1007) | +13.8 % |

With DQN as the base controller, the guard also did not help: 14.6 % vs 15.4 % without yielding, and 2 vs 0 induced gridlocks with yielding (`ai/README.md`, *302 rerun*). The guard was tuned on the debug seeds only and does not generalise. Over all 30 seeds the count is 3 induced gridlocks with the guard and 3 without. Issue #4 stays open. A next attempt should use a fresh debug set (e.g. 2020–2039), so the held-out seeds stay untouched.

### 2.8 Release, handback and recovery

- **Release.** When the EV's route index moves past the approach edge (it has crossed the stop line), the preemption ends and a `preemption_ended` event is logged.
- **Handback.** The base controller resumes **from the current phase-machine state**. There is no forced switch and no reset. Min green, yellow and all-red stay enforced, so the handback can never violate a limit. The first phase change after a release is emitted as a `signal_command` with `mode: recovery`.
- **Recovery, online indicator.** A `recovery_completed` event is logged when the intersection's total queue is back to its level at activation, within tolerance.
- **Recovery, acceptance metric (offline).** The per-second intersection queue is compared with the **matched run without preemption** (same seed, demand, controller and EVs). Recovery time τ is the smallest delay after release such that, for 60 consecutive seconds, Q_pre − Q_base ≤ max(10 % · Q_base, 2 veh). Both series are smoothed with a 30 s moving average. The test is **one-sided**: an intersection that ends up better off than without preemption counts as recovered. If the next preemption at the same intersection, or the end of the run, comes first, the release is *censored*. The bound for "bounded recovery" is 180 s (ASSUMPTION).

## 3. Outputs

| Output | Contract |
|---|---|
| One message per accepted EV | `emergency_request` (schema-validated) |
| Events `emergency_request_received`, `preemption_started` (ETA, vehicles to clear, look-ahead rank), `preemption_ended` (duration, reason, reservices), `recovery_completed`; `synthetic: true` | `system_log_event` (feeds TASK-303) |
| Phase changes during preemption: `issuer: emergency_preemption`, `mode: preemption`, `emergency_request_id`; the first change after release: `mode: recovery` | `signal_command` |

## 4. Simulated scenario (placeholder)

| Item | Value | Status |
|---|---|---|
| EVs per run | 10 on the fixture's KPI corridor route, evenly spaced between warm-up + 120 s and end − 900 s with seeded jitter; 30 % fire trucks. The plan said 20; with 10 (one about every 4–5 min), recovery can be measured before the next preemption at the same intersection. Accepted deviation | — |
| Pairing | The same seed gives identical EV times and background demand, with and without preemption | — |
| EV behaviour, default | **Obeys signals** (no SUMO `bluelight` device, so other drivers do not yield); speedFactor 1.3 | Approved ASSUMPTION |
| EV behaviour, drivers-yield variant ([#5](https://github.com/Decuayer/feng497-smart-corridor/issues/5)) | `ai/configs/emergency_yield.yaml`: SUMO `bluelight` device on both EV vTypes (reaction distance 25 m, SUMO default), plus the sublane model (`--lateral-resolution 0.8`) so vehicles can move aside within a lane and form a rescue lane. Applied to the baseline **and** the preemption run, so each pair stays matched | MUST |
| `toy_corridor` | `eastbound` route W → E, 3.0 km, 6 agent lights | — |
| `osm_corridor` | Corridor-focused demand (background trips + corridor through traffic + cross traffic at every agent light, so every controlled light sees demand); KPI route `konak_to_alsancak`, 3.18 km (2.97 km before the route-length fix in the onboarding PR; same edges), 6 agent lights + 4 background lights, generated by `ai/scripts/build_osm_corridor.py` | — |

### 4.1 SUMO bluelight semantics (as measured, SUMO 1.28)

- **Red lights.** An EV with the device **drives through a red light when the road ahead is free**. On a near-empty network (demand scale 0.001, seeds 2000–2002), its transit time is the same with and without preemption: toy 172 s vs 172 s, OSM 214 s vs 215 s. Without the device it is 274 s vs 173 s. In traffic it still waits behind the queue in front of it: on toy debug seed 2000 without preemption it spent 459 EV-seconds stopped behind red-light queues, or 237 with the sublane model.
- **Safety monitor.** The red-light passing is a vehicle behaviour. It is not a signal state, so the SafetyMonitor (which checks the signal states) is unaffected, and conflicting greens are still never shown.
- **Other drivers.** Vehicles within the reaction distance give way. Without the sublane model the effect is small: EV transit 432 → 423 s on that seed. With the sublane model it is 418 → 410 s.
- **Matched baselines.** Because the sublane model changes all traffic, the yield variant's baselines differ from the default variant's baselines. Each variant is only compared with its own matched baseline.

## 5. Acceptance measurement

Run with `python -m corridor_ai.emergency.evaluate` (commands in `ai/README.md`).

- **Baseline** (ASSUMPTION, approved): same scenario, same seeds, same EV insertion times, **no preemption**. Reported separately for the fixed-time and the MARL controller.
- **EV transit time** = tripinfo `duration` of each EV over the full corridor route.
- **Improvement** = 1 − median(T_preempt) / median(T_baseline). The mean-based value and a paired Wilcoxon test on per-seed means are also reported.
- **Target:** ≥ 50 %.
- **Safety:** monitor violations and drift summed over all runs (target 0).
- **Recovery:** distribution of τ, share ≤ 180 s, censored count.
- **Side effects:** change in non-EV mean travel time and waiting time.
- **Gridlock:** a run counts as gridlocked if not every EV reached the end of its route within the horizon. *Preemption-induced* means gridlocked with preemption while the matched baseline is not (#4 acceptance: 0).

Results: see `ai/README.md` (section *302*). Every table carries the placeholder-fixture disclaimer.

## 6. Limitations

- **Gridlock risk on the OSM placeholder ([#4](https://github.com/Decuayer/feng497-smart-corridor/issues/4), deferred, open).** With fixed-time base control and the guard off (default), preemption still induces gridlocks on the held-out seeds: 2 of 10 without yielding, 1 of 10 with it. With DQN as the base controller (the main MARL controller), no gridlock was induced in either variant. The OSM scenario is an uncalibrated placeholder, and its fixed-time baseline is itself close to saturation.
- **MARL baselines over 1 h.** The 301b IPPO policies (trained on 1800 s episodes) gridlock most OSM baseline runs over the 3600 s emergency horizon. Improvements against them are not valid. DQN does not have this problem to the same extent.
- **SUMO crashes.** SUMO 1.28 segfaulted in 2 of 50 OSM pairs of the yield variant (sublane model plus `bluelight`). Those pairs are excluded and reported.

- In the default variant, EVs do not get a rescue lane, so after pre-clearing they still follow slower cars at about 50 km/h. On the 3 km toy corridor this caps the improvement against the MARL baseline at about 31 %. In the yield variant the cap is about 28 %, because yielding also speeds up the baseline.
- Non-agent lights on the route are not preempted.
- Flush model parameters (2 s start-up, 2 s/veh) are ASSUMPTIONS until calibrated on the real network and with `analysis/` (Ayça).
- The original 302 run used short "smoke" policies. The rerun uses the 301b policies (see `ai/README.md`, *302 rerun*).
