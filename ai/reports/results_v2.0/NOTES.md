## Street measures that were screened out

Tuning seeds 2000–2002 only, so **3 runs per cell and no test of significance**. Change of the total delay
against the same signals on today's streets.

| Measure | B0, evening | S1, evening | Morning | Why it is out |
|---|---|---|---|---|
| No left turn Mürsel Paşa Blv. → Basmane | +11.6 % | −7.1 % | B0 +17.4 %, S1 +7.8 % | Worse in three of four cases |
| No left turn Fevzi Paşa Blv. → Gazi Osman Paşa Blv. | +7.5 % | +26.8 % | not run | Worse in the evening |
| No left turn Şair Eşref Blv. → Mustafa Enver Bey Cd. | +52.3 % | +15.5 % | not run | Worse in the evening |
| Signal at the merge behind the Konak tunnel | +3.2 % | +9.3 % | not run | Worse in the evening |
| Parked cars in the kerb lane of six streets (added to the twin) | +0.3 % | +5.1 % | not run | Small effect, and the real number of parked cars is not known |
| Merging by priority instead of alternating (26 merges) | +22.1 % | +45.3 % | not run | The twin already assumes that drivers alternate, so this is no further gain. It shows that merging behaviour matters and should be checked in the field |

## Limitations

- **One slip road distorts Alsancak Station.** On the 32 m Ziya Gökalp link, left-turners must give way to
  Talatpaşa Blv. and hardly get through: 2–14 vehicles in the peak hour, against 283–531 per hour counted by the
  camera at midday. These few vehicles make up 17–28 % of the junction's delay in the peaks, under B0, B1 and S1 alike.
  `tables/los_approaches.csv` shows the vehicles per approach; a delay based on a handful of them means little.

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
