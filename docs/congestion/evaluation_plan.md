# Evaluation plan: congestion strategies on `izmir_twin_v2`

Status: **DRAFT**. The plan is registered by the commit that changes this line to REGISTERED. No run
on a test seed (1000–1011) happens before that commit; `corridor_ai.congestion.evaluate` refuses
those seeds without `--final`. Simulation only.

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
