## Limitations

- The twin serves 87–89 % of the two morning counts and misses the GEH target in both peaks. There is no
  evening count inside the area: the evening demand is the morning count times 1.14 (ASSUMPTION).
  [Validation report](../../../simulation/validation/REPORT_v2.md).
- B0 stands for today's plans, which are not known. The comparison with B1 does not depend on them.
- Drivers keep their destinations and mostly their routes. New traffic attracted by faster streets is not modelled.
- Pedestrians, the tram and two-wheelers between lanes are not modelled.
- Adaptive strategies read perfect queue counts, except in the robustness cases.
- Side streets: the 95th percentile is taken over the approaches, so it describes the worst streets, not the
  worst driver.

## Changes since v1.0

| | v1.0 | v2.0 |
|---|---|---|
| Twin | `izmir_twin_v1`, 25 % of the counted peak demand, free-flowing | `izmir_twin_v2`, 100 %, congested |
| Primary KPI | Travel time of finished trips | Total delay, with the vehicles that never get in |
| Baselines | Fixed-time, Webster | B0 (assumed plans of today) **and** B1 (plans re-timed for the demand) |
| Lights | Six pilots | Every light of the area |
| Seeds | 10 | 12, plan registered before the first run |
| Statistics | Wilcoxon | Paired t-test with Holm's correction, sign-flip test as a check |
| New | – | Max-pressure, spillback guard, gating, street works, congestion-aware MARL, robustness cases |

**The numbers of v1.0 and v2.0 must not be compared with each other.** They describe different traffic. v1.0
stays as it was published: [results v1.0](../results_v1.0/REPORT.md).
