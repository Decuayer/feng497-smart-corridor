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
| S2 | The v1.0 method (Double DQN, queue reward), retrained on the v2 twin | all |
| S3 | Congestion-aware MARL: pressure reward, spillback penalty, throughput, demand curriculum | all |
| +S4 | Spillback guard on top of a strategy | as the strategy |
| +S5 | Perimeter gating of the Alsancak core on top of a strategy | gate lights |
| S6 | Street measures (bus bays, turn bans, new signals), with B0 and with the best strategy | – |

The same strategies also run on the six pilots only (`@six`), because the project controls six.

## Design

- **Scenarios:** `pm_peak_100` (primary), `am_peak_100`, `pm_peak_110`, `pm_peak_120`, `pm_incident`,
  `event_kordon`, `offpeak`.
- **Run:** 30 min warm-up under B0 for every strategy, then 60 min peak and 30 min cool-down under the
  strategy. Every vehicle counts, also those that never enter.
- **Seeds:** tuning on 2000–2002 only; training on seeds ≥ 10,000; validation of the twin on 3000–3004;
  final evaluation on the 12 held-out seeds 1000–1011, once.
- **Pairing:** the same demand and the same seed for every strategy.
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
Webster).

## Choice of the package

The recommended package is the strategy with the lowest total delay on the **calibration seeds**. It is
fixed in this file before the final run; the final run then only estimates its effect.
