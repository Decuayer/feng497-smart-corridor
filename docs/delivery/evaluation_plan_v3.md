# Evaluation plan: results v3.0

Status: **DRAFT**. The held-out seeds 1100-1111 stay closed until this line says REGISTERED.
Simulation only.

## What changed since results v2.0

- `izmir_twin_v3` did not validate better than v2, and its ranking of the strategies flips with an assumption
  about the demand (`tuning_v3.md`). **So the strategies are ranked on `izmir_twin_v2`.** v3 is used for the length
  of queues only.
- The evening of v2.0 used a wrong factor. `pm_normal` is the evening with the right one (0.851 of the
  morning); `pm_peak_100` stays as an overload scenario.
- The demand of v2.0 was solved on the capacities of today's assumed plans. `*_planfree` drops that.

## Questions

1. **Primary:** do B1 and S1 cut the total delay against B0 on `am_peak_100` and on `pm_normal`?
2. Does the answer hold on `am_peak_100_planfree` and `pm_peak_100_planfree`?
3. What do they do to side streets and pilot waiting, and does S1-fair avoid that price?
4. Does the learned selection of lights (`s3_select`) beat both B1 and S1?
5. How much faster is an ambulance with the green wave, on the same route, and how close is that to the best possible?

## Design

- **Scenarios:** am_peak_100, pm_normal (primary); am_peak_100_planfree, pm_peak_100_planfree; pm_peak_100,
  pm_peak_110, pm_incident, offpeak.
- **Strategies:** b0, b1, s1_acyclic, s1_fair, s3_select. All parameters come from `tuning_v3.md`, on seeds
  2000-2002. B1 is designed on the traffic of the period; `pm_normal` and `*_planfree` have their own.
- **Not tuned on:** `pm_normal`. No strategy has been run on it before this plan.
- **Seeds:** 1100-1111, once. Same demand, seed and B0 warm-up for every strategy.
- **Learned selection:** three training seeds; the test seed modulo 3 picks one, the best is not selected.

- **Ambulance:** B0 and S1 on am_peak_100, pm_normal and pm_peak_100. Every seed runs without and with the wave, on the
  corridor route and on the fastest route. The wave is the variant chosen in `tuning_v3.md`, point 5. The best possible
  time comes from the same trips on an almost empty network (2 % of the traffic).
- **Faults:** S1 on am_peak_100 with 10 % and 30 % of the detectors out, 20 % noise, 30 % bias, and a lost link.

## Statistics

As in results v2.0: paired differences with a 95 % t-interval; two-sided paired t-test; Holm correction over
strategy x primary scenario (4 strategies x 2) against B0. The other six scenarios form a second
family (4 x 6). Question 4 compares `s3_select` with B1 and with S1 on the two primary scenarios
(4 comparisons, a third family). The ambulance variants are a fourth family. "Better" is
written only for an adjusted p < 0.05. Side streets (p95) and pilot waiting are reported for every
strategy next to its gain. No run is dropped; one safety violation disqualifies a strategy.

## Known limits, before any result

- Seeds 2000-2002 were used for tuning and for the sensitivity test, so the numbers in `tuning_v3.md` are not
  evidence.
- The plans of today are assumed. Every comparison with B0 inherits that.
- Both demand builds are models. Agreement between them is robustness, not proof.
