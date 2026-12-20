# Evaluation plan: congestion strategies on `izmir_twin_v2`

Status: **REGISTERED** on 2026-12-20, by the commit that added this line. `corridor_ai.congestion.evaluate`
refuses the test seeds (1000–1011) without `--final`, and `final.py` refuses them until this line says
REGISTERED. Simulation only.

**Disclosure.** Seeds 1000–1002 were not completely untouched: an earlier build of the camera-calibrated
scenario on this twin ran on them by a wrong default. It compared camera counts with the model, not
strategies, and nothing in this plan was chosen from it. The scenario was rebuilt on seeds 3000–3002, and
its command now refuses the test seeds. Results v1.0 used seeds 1000–1009 on the older twin
`izmir_twin_v1`, with other streets and other demand. To let a reader check that this does not matter, the
primary result is also reported for seeds 1003–1011 alone.

## Question

Which strategy, or combination, reduces congestion in the Alsancak–Konak area at 100 % of the peak
demand, compared with (a) plans like today's and (b) what a city would do first: better fixed-time
plans?

## Strategies

| Id | Strategy | Lights |
|---|---|---|
| B0 | Long-cycle fixed-time plans, 90–120 s (ASSUMPTION for today's plans) | all |
| B1 | Optimised fixed-time: Webster splits per period, common cycle, offsets on the main flows | all |
| B2 | Vehicle-actuated | all |
| S1 | Max-pressure with finite storage, cyclic and acyclic | all |
| S2 | The v1.0 methods (Double DQN and IPPO, queue reward), retrained on the v2 twin | all |
| S3 | Congestion-aware MARL: pressure reward, spillback penalty, throughput, demand curriculum, and a 20 s hold on the greens (20 s against 35 s on the tuning seeds) | all |
| +S4 | Spillback guard on top of a strategy | as the strategy |
| +S5 | Perimeter gating of the Alsancak core on top of a strategy | gate lights |
| S6 | Street measures (bus bays, turn bans, new signals), with B0, B1 and the package strategy, in the two peaks | – |

The rule-based strategies (B1, B2, S1) also run on the six pilots only (`@six`), because the project
controls six. S2 and S3 do not: a learned policy fits the set of lights it was trained on.

**Street measures in the final run.** Eight single measures were screened on the tuning seeds. Only bus
bays and the ban on left turns from Gazi Osman Paşa Blv. at Çankaya lowered the delay in both peaks.
These two and their combination (`street_package`) go into the final run. The other six are reported
with their tuning results (3 seeds, no test of significance), as screened out.

## Design

- **Scenarios:** `pm_peak_100` (primary), `am_peak_100`, `pm_peak_110`, `pm_peak_120`, `pm_incident`,
  `event_kordon`, `offpeak`.
- **Run:** 30 min warm-up under B0 for every strategy, then 60 min peak and 30 min cool-down under the
  strategy. Every vehicle counts, also those that never enter.
- **Seeds:** tuning on 2000–2002 only; training on seeds ≥ 10,000; validation of the twin on 3000–3004;
  final evaluation on the 12 held-out seeds 1000–1011, once.
- **Pairing:** the same demand and the same seed for every strategy.
- **Street measures** are compared with B0 and B1 on today's streets, so that a measure cannot hide in
  its own baseline. B1 is re-timed for the streets as rebuilt, as a city would do.
- **Ablations** on `pm_peak_100`: S3 without hold, with the queue reward, without the spillback penalty,
  without the curriculum; the package strategy with guard and with gating.
- **Emergency** on `pm_peak_100`, `am_peak_100` and `offpeak`, for B0 and the package strategy: no green
  wave, green wave, and both with drivers that make way (ASSUMPTION). The ceiling is the same trip with
  2 % of the traffic and every light pre-cleared; the variants with drivers that make way have their own
  ceiling, because those vehicles may also drive faster. The seed is the unit of the statistics.
- Learned policies are tested over all their training seeds (test seed modulo number of training
  seeds picks the checkpoint); the best one is not selected.

## KPIs

**Primary:** total delay (veh-h) on `pm_peak_100` = time lost in the network + time waiting outside a
full entry, over the 90 min after the warm-up.

**Secondary:** throughput; vehicles left or never entered; network speed; time above the critical
accumulation and recovery time; travel time and 90th percentile on the named routes; bus time per km;
HCM control delay and level of service per pilot and approach; maximum queue; spillback events;
longest red and 95th percentile of side-street delay; CO₂, fuel and stops per vehicle; teleports and
deadlocks. Safety violations must be 0 in every run; one violation disqualifies the strategy.

## Statistics

- Mean paired difference against B0 **and** B1 with a 95 % t-interval, and the effect size d_z.
- Two-sided paired t-test on the differences. The exact sign-flip permutation test is reported next to
  it as a check without the normality assumption. (Changed before registration: the draft used the
  permutation test for the corrected p-values, but with 12 seeds its smallest p is 2/4096 = 0.0005,
  which Holm's correction over about 100 comparisons turns into 0.05, so no result could pass.)
- Holm correction over the family strategy × scenario of the primary KPI, separately against B0 and
  against B1. Secondary KPIs are corrected within their own family and reported as supporting
  evidence.
- "Better" is written only for an adjusted p < 0.05. All other results, negative ones included, are
  reported with their interval. No seed, scenario or run is dropped; a failed run stops the report.

## Robustness (the recommended strategy, B0 and B1, on `pm_peak_100`)

Demand −20, −10, +10, +20 %; incident; detector dropout (10 % and 30 % of lanes) and count noise
(±20 %); camera counts wrong by ±30 %; loss of the central link in mid-peak (fallback: local adaptive
Webster). Fixed-time plans need neither detectors nor the link: in those cases the undisturbed B0 and
B1 are the comparison. The link is lost in the middle of the peak hour and stays lost.

## Choice of the package

**Rule**, written before the tuning runs of all candidates were complete: the recommended signal strategy
is the one with the lowest total delay on the tuning seeds 2000–2002, as the mean of its relative
difference to B0 in `pm_peak_100` and `am_peak_100`, among the strategies without a safety violation.
Guard and gating variants are candidates too. The street measures are added to it as a separate step.

If the chosen strategy makes the side streets wait longer than B0, the recommendation names that next to
the gain and gives the best strategy without that price as the alternative. The final run then only
estimates the effects; it does not change the choice.

**Outcome** (tuning seeds, 3 per peak, no significance claimed; no safety violation in any run). Change of
the total delay against B0:

| Strategy | Mean of both peaks | Evening | Morning | Side streets, 95th percentile, evening / morning |
|---|---|---|---|---|
| **S1 acyclic (chosen)** | **−18.6 %** | −27.1 % | −10.0 % | +52 % / +83 % |
| B1 (alternative) | −14.1 % | −21.0 % | −7.2 % | −31 % / −32 % |
| S1 acyclic + gating | −13.9 % | −24.0 % | −3.8 % | +45 % / +83 % |
| S1 acyclic + guard | −7.1 % | −18.1 % | +3.9 % | +80 % / +119 % |
| B2 on the six pilots | −4.5 % | −4.0 % | −4.9 % | +8 % / +36 % |
| S1 acyclic on the six pilots | −4.3 % | −3.4 % | −5.2 % | −10 % / +1 % |
| B1 + guard | −4.2 % | −10.5 % | +2.2 % | −25 % / −10 % |
| S1 cyclic | −3.3 % | −14.5 % | +7.9 % | +47 % / +27 % |
| B1 on the six pilots | −2.4 % | −2.1 % | −2.6 % | +10 % / −8 % |
| S1 cyclic on the six pilots | +1.0 % | −0.4 % | +2.3 % | +5 % / +39 % |
| B2 | +7.6 % | −10.5 % | +25.8 % | +63 % / +94 % |
| S3 | +11.7 % | −2.8 % | +26.1 % | +5 % / −13 % |
| S2 IPPO | +17.1 % | +16.3 % | +17.8 % | −30 % / −18 % |
| S2 DQN | +31.4 % | +9.9 % | +53.0 % | −27 % / +0 % |

The package is **S1 acyclic**, with the street measures as a separate step. **B1** is the alternative for a
city that does not accept longer waits in the side streets. The exact lists of the final run are in the
`final:` block of `ai/configs/strategies.yaml`. Two S3 ablations (without spillback penalty, without
curriculum) were still training at registration; their settings were fixed in
`ai/configs/marl_v2_abl_*.yaml`, and nothing is chosen from them.
