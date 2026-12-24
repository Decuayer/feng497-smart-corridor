# Results v3.0

**Simulation only.** SUMO digital twin izmir_twin_v2 (simulation). 972 runs, held-out seeds 1100–1111, [registered plan](../../../docs/delivery/evaluation_plan_v3.md). ± is a 95 % confidence interval. **Bold** changes are clear after Holm's correction (p < 0.05); all others are "no clear difference".

## Total delay against today's plans (primary question)

| Strategy | Morning peak (counted) | Evening peak (factor 0.851) |
| --- | --- | --- |
| B1 re-timed fixed plans | **−9.6 % ± 4.0**, p 0.001 | −4.4 % ± 3.5, p 0.052 |
| S1 max-pressure | **−12.7 % ± 5.0**, p < 0.001 | **−6.2 % ± 2.6**, p 0.001 |
| S1-fair | +3.4 % ± 6.1, p 0.495 | +1.4 % ± 2.6, p 0.495 |
| S3-select (learned choice of lights) | **−17.6 % ± 4.0**, p < 0.001 | **−8.0 % ± 2.9**, p < 0.001 |

## The other scenarios

| Strategy | Morning, demand not fitted to today's plans | Evening overload, demand not fitted to today's plans | Evening overload (factor 1.14) | Evening overload +10 % | Evening overload with an incident | Off-peak |
| --- | --- | --- | --- | --- | --- | --- |
| B1 re-timed fixed plans | −3.0 % ± 2.8 | **−12.4 % ± 2.0** | **−19.0 % ± 2.5** | **−11.4 % ± 1.3** | **−18.8 % ± 2.5** | **+9.0 % ± 3.6** |
| S1 max-pressure | **−5.3 % ± 1.9** | **−19.9 % ± 2.4** | **−27.7 % ± 3.2** | **−12.2 % ± 1.2** | **−26.0 % ± 3.3** | **−11.8 % ± 2.4** |
| S1-fair | **+2.9 % ± 2.1** | **−12.4 % ± 2.0** | **−17.1 % ± 3.3** | **−7.3 % ± 1.8** | **−17.0 % ± 2.6** | **−15.2 % ± 2.2** |
| S3-select (learned choice of lights) | −2.6 % ± 4.2 | **−15.1 % ± 2.2** | **−22.1 % ± 4.4** | **−12.0 % ± 2.6** | **−22.5 % ± 4.4** | **−15.9 % ± 2.9** |

![v3_0_scenarios](figures/v3_0_scenarios.png)

## What it costs, and what else changes

![v3_0_gain_and_price](figures/v3_0_gain_and_price.png)

### Morning peak (counted)

| Metric | B0 today's plans (assumed) | B1 re-timed fixed plans | S1 max-pressure | S1-fair | S3-select (learned choice of lights) |
| --- | --- | --- | --- | --- | --- |
| Total delay (veh-h) | 2,331 | 2,108 (**−9.6 % ± 4.0**) | 2,035 (**−12.7 % ± 5.0**) | 2,410 (+3.4 % ± 6.1) | 1,922 (**−17.6 % ± 4.0**) |
| Delay per vehicle (s/veh) | 443 | 400 (**−9.6 % ± 4.0**) | 386 (**−12.7 % ± 5.0**) | 458 (+3.4 % ± 6.1) | 365 (**−17.6 % ± 4.0**) |
| Side streets: 95th percentile delay (s/veh) | 309 | 207 (**−32.8 % ± 21.9**) | 484 (**+56.8 % ± 32.6**) | 308 (−0.2 % ± 17.6) | 204 (**−33.8 % ± 20.5**) |
| Control delay at the six pilots (s/veh) | 32.7 | 35.4 (**+8.4 % ± 5.4**) | 31.3 (−4.1 % ± 5.0) | 33.6 (+2.7 % ± 3.3) | 35.9 (+9.7 % ± 11.6) |
| Finished trips (veh/h) | 11,283 | 11,452 (**+1.5 % ± 0.6**) | 11,543 (**+2.3 % ± 0.7**) | 11,258 (−0.2 % ± 1.0) | 11,564 (**+2.5 % ± 0.7**) |
| Network speed (km/h) | 19.6 | 20.8 (**+6.2 % ± 2.8**) | 21.2 (**+8.1 % ± 3.0**) | 18.9 (−3.6 % ± 3.5) | 21.9 (**+11.6 % ± 3.1**) |
| CO₂ (g/km) | 393 | 379 (**−3.6 % ± 1.9**) | 371 (**−5.7 % ± 2.1**) | 405 (+3.0 % ± 2.6) | 367 (**−6.6 % ± 2.1**) |
| Fuel (l/100 km) | 17.1 | 16.5 (**−3.6 % ± 1.9**) | 16.1 (**−5.7 % ± 2.1**) | 17.6 (+3.0 % ± 2.6) | 15.9 (**−6.6 % ± 2.1**) |
| ESHOT bus travel time (min/km) | 3.98 | 3.31 (**−16.8 % ± 8.9**) | 3.58 (−10.1 % ± 9.5) | 3.87 (−2.8 % ± 8.6) | 3.52 (−11.7 % ± 10.4) |
| Longest queue at the pilots (m) | 319 | 340 (+6.5 % ± 7.9) | 339 (+6.3 % ± 6.0) | 331 (+3.5 % ± 3.1) | 341 (**+6.7 % ± 3.4**) |
| Vehicles removed from a jam by the simulator (veh) | 12.8 | 10.2 (−20.1 % ± 58.4) | 14.7 (+14.3 % ± 55.4) | 13.5 (+5.2 % ± 50.8) | 8.75 (−31.8 % ± 42.4) |

### Evening peak (factor 0.851)

| Metric | B0 today's plans (assumed) | B1 re-timed fixed plans | S1 max-pressure | S1-fair | S3-select (learned choice of lights) |
| --- | --- | --- | --- | --- | --- |
| Total delay (veh-h) | 1,759 | 1,682 (−4.4 % ± 3.5) | 1,650 (**−6.2 % ± 2.6**) | 1,783 (+1.4 % ± 2.6) | 1,618 (**−8.0 % ± 2.9**) |
| Delay per vehicle (s/veh) | 379 | 362 (−4.4 % ± 3.5) | 355 (**−6.2 % ± 2.6**) | 384 (+1.4 % ± 2.6) | 349 (**−8.0 % ± 2.9**) |
| Side streets: 95th percentile delay (s/veh) | 176 | 153 (−12.8 % ± 16.2) | 361 (**+105.0 % ± 32.8**) | 205 (+16.3 % ± 18.8) | 154 (−12.6 % ± 25.7) |
| Control delay at the six pilots (s/veh) | 29.0 | 21.3 (**−26.5 % ± 5.5**) | 24.4 (**−15.8 % ± 4.2**) | 26.4 (**−9.1 % ± 4.6**) | 27.8 (−4.2 % ± 4.7) |
| Finished trips (veh/h) | 9,925 | 9,958 (+0.3 % ± 0.4) | 9,918 (−0.1 % ± 0.2) | 9,953 (+0.3 % ± 0.2) | 9,998 (**+0.7 % ± 0.2**) |
| Network speed (km/h) | 21.5 | 21.9 (+1.9 % ± 2.8) | 22.7 (**+5.3 % ± 1.8**) | 21.0 (−2.4 % ± 1.9) | 22.5 (**+4.3 % ± 2.0**) |
| CO₂ (g/km) | 372 | 365 (−1.8 % ± 2.1) | 351 (**−5.6 % ± 1.4**) | 375 (+0.9 % ± 1.5) | 358 (**−3.6 % ± 1.7**) |
| Fuel (l/100 km) | 16.1 | 15.9 (−1.8 % ± 2.1) | 15.2 (**−5.6 % ± 1.4**) | 16.3 (+0.9 % ± 1.5) | 15.6 (**−3.6 % ± 1.7**) |
| ESHOT bus travel time (min/km) | 2.64 | 2.41 (**−8.6 % ± 5.5**) | 2.20 (**−16.6 % ± 5.6**) | 2.43 (**−7.9 % ± 4.4**) | 2.26 (**−14.3 % ± 5.3**) |
| Longest queue at the pilots (m) | 258 | 216 (−16.5 % ± 14.8) | 300 (**+16.2 % ± 7.4**) | 274 (+6.1 % ± 12.5) | 279 (+8.2 % ± 10.8) |
| Vehicles removed from a jam by the simulator (veh) | 8.08 | 9.83 (+21.6 % ± 70.2) | 15.2 (+87.6 % ± 101.9) | 8.58 (+6.2 % ± 35.2) | 5.67 (−29.9 % ± 26.5) |

## Does the learned choice of lights beat what it is built from?

Total delay of S3-select against B1 and against max-pressure, same seeds, Holm's correction over these rows.

| Scenario | Against | Change |
| --- | --- | --- |
| Morning peak (counted) | B1 re-timed fixed plans | **−8.8 % ± 2.5** |
| Morning peak (counted) | S1 max-pressure | **−5.5 % ± 4.1** |
| Evening peak (factor 0.851) | B1 re-timed fixed plans | −3.8 % ± 4.5 |
| Evening peak (factor 0.851) | S1 max-pressure | −1.9 % ± 2.3 |

## Ambulance

The change is against no green wave **on the same route**. The column _against today_ also contains the choice of a faster route, where there is one; it is not credited to the green wave. The last column is the price for the other traffic, against the same route without a wave (interval without Holm's correction).

![v3_0_ambulance](figures/v3_0_ambulance.png)

| Scenario | Signals | Variant | Without (s) | With (s) | Change | Possible | Share | ≥ 50 %? | Against today, all together | Delay of all traffic |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Morning peak (counted) | B0 today's plans (assumed) | tuned wave | 569 | 309 | **−45.7 % ± 2.0** | −51 % | 90 % | no | **−45.7 % ± 2.0** | +41.0 % ± 5.2 |
| Morning peak (counted) | B0 today's plans (assumed) | tuned wave, fastest route | 255 | 212 | **−16.7 % ± 3.1** | −37 % | 45 % | no | **−62.7 % ± 2.2** | +6.2 % ± 3.9 |
| Morning peak (counted) | B0 today's plans (assumed) | wave of v2.0 | 569 | 315 | **−44.7 % ± 1.9** | −51 % | 88 % | no | **−44.7 % ± 1.9** | +4.2 % ± 4.7 |
| Morning peak (counted) | S1 max-pressure | tuned wave | 499 | 301 | **−39.7 % ± 2.5** | −44 % | 90 % | no | **−47.1 % ± 1.9** | +40.4 % ± 4.6 |
| Morning peak (counted) | S1 max-pressure | tuned wave, fastest route | 268 | 210 | **−21.9 % ± 2.6** | −40 % | 54 % | no | **−63.2 % ± 1.7** | +1.3 % ± 4.9 |
| Morning peak (counted) | S1 max-pressure | wave of v2.0 | 499 | 308 | **−38.4 % ± 2.6** | −44 % | 87 % | no | **−45.9 % ± 2.5** | +4.6 % ± 5.0 |
| Evening peak (factor 0.851) | B0 today's plans (assumed) | tuned wave | 554 | 302 | **−45.4 % ± 2.4** | −49 % | 92 % | no | **−45.4 % ± 2.4** | +40.2 % ± 3.7 |
| Evening peak (factor 0.851) | B0 today's plans (assumed) | tuned wave, fastest route | 234 | 202 | **−14.0 % ± 2.6** | −31 % | 45 % | no | **−63.6 % ± 2.4** | +7.8 % ± 0.8 |
| Evening peak (factor 0.851) | B0 today's plans (assumed) | wave of v2.0 | 554 | 310 | **−44.0 % ± 2.3** | −49 % | 89 % | no | **−44.0 % ± 2.3** | +1.3 % ± 2.9 |
| Evening peak (factor 0.851) | S1 max-pressure | tuned wave | 480 | 298 | **−37.9 % ± 4.3** | −42 % | 91 % | no | **−46.2 % ± 2.9** | +34.1 % ± 4.7 |
| Evening peak (factor 0.851) | S1 max-pressure | tuned wave, fastest route | 254 | 203 | **−20.2 % ± 2.1** | −37 % | 55 % | no | **−63.4 % ± 1.8** | +1.4 % ± 2.0 |
| Evening peak (factor 0.851) | S1 max-pressure | wave of v2.0 | 480 | 307 | **−36.0 % ± 4.0** | −42 % | 86 % | no | **−44.5 % ± 1.9** | +1.3 % ± 1.7 |
| Evening overload (factor 1.14) | B0 today's plans (assumed) | tuned wave | 588 | 300 | **−49.0 % ± 2.0** | −52 % | 94 % | no | **−49.0 % ± 2.0** | +9.3 % ± 3.0 |
| Evening overload (factor 1.14) | B0 today's plans (assumed) | tuned wave, fastest route | 231 | 194 | **−15.7 % ± 3.3** | −31 % | 51 % | no | **−66.9 % ± 2.5** | +5.2 % ± 2.3 |
| Evening overload (factor 1.14) | B0 today's plans (assumed) | wave of v2.0 | 588 | 318 | **−45.9 % ± 1.9** | −52 % | 88 % | no | **−45.9 % ± 1.9** | +1.3 % ± 1.8 |
| Evening overload (factor 1.14) | S1 max-pressure | tuned wave | 476 | 292 | **−38.7 % ± 2.8** | −41 % | 94 % | no | **−50.3 % ± 2.5** | +26.0 % ± 3.8 |
| Evening overload (factor 1.14) | S1 max-pressure | tuned wave, fastest route | 248 | 195 | **−21.4 % ± 3.2** | −36 % | 60 % | no | **−66.9 % ± 2.5** | +1.5 % ± 4.0 |
| Evening overload (factor 1.14) | S1 max-pressure | wave of v2.0 | 476 | 302 | **−36.6 % ± 3.3** | −41 % | 89 % | no | **−48.6 % ± 2.3** | +3.3 % ± 3.3 |

## Robustness

| Case | vs B0 | vs B1 | vs itself undisturbed |
| --- | --- | --- | --- |
| dropout10 | −4.6 % ± 8.2 | +5.5 % ± 9.2 | +9.3 % ± 10.5 |
| dropout30 | **+13.5 % ± 10.5** | **+25.5 % ± 12.8** | **+30.1 % ± 15.1** |
| noise20 | **−13.0 % ± 4.2** | −3.8 % ± 4.8 | −0.4 % ± 5.6 |
| bias30 | **−11.1 % ± 5.1** | −1.7 % ± 3.9 | +1.8 % ± 3.6 |
| link_loss | +3.6 % ± 7.1 | **+14.5 % ± 6.5** | **+18.7 % ± 5.5** |

Signal safety violations: **0** in 972 runs.

## Answers to the registered questions

1. **Do B1 and S1 cut the total delay in both peaks?** S1 does (−12.7 % and −6.2 %). B1 does in the morning (−9.6 %);
   in the evening its −4.4 % is no clear difference.
2. **Does it hold when the demand is not fitted to today's plans?** In the evening overload yes. In the morning S1 keeps a
   smaller gain (−5.3 %), B1 has none that is clear.
3. **What is the price, and does S1-fair avoid it?** S1 makes the slowest side streets slower: +57 % in the morning and
   +105 % in the evening. S1-fair shows no clear rise there, but it also loses the gain: no clear change in either peak.
   As a compromise it failed.
4. **Does the learned choice of lights beat both?** In the morning yes, against B1 (−8.8 %) and against S1 (−5.5 %). In the
   evening neither difference is clear. Against today's plans it has the lowest delay in both peaks (−17.6 % and −8.0 %),
   with no clear rise on the side streets.
5. **How much faster is the ambulance?** The registered answer (tuned wave, today's plans, corridor route) is −45.7 %,
   −45.4 % and −49.0 %. The target of 50 % is missed in all three. An empty road would give 49 to 52 %.

## What speaks against the best results

- **The tuned wave is a bad trade.** It is 6 to 18 s faster than the wave of v2.0, but in the two peaks it adds 40 % to
  the delay of all other traffic; the wave of v2.0 has no clear price (+1 to +4 %). The demo keeps the wave of v2.0.
  Tuning had looked at the overload scenario only, where the price is 9 %.
- **S3-select has no clear gain on the morning demand that is not fitted to today's plans** (−2.6 % ± 4.2).
- **The learned choice is not stable.** Three trainings kept B1 at 17, 19 and 23 of 38 lights; only 8 lights are common to
  all. The result is the average over the three, not the best one.
- **Faults were tested for S1 only.** With 10 % of the detectors out its gain is no longer clear; with 30 % out, traffic is
  13.5 % worse than today. S3-select uses the same detectors and was not tested.
- B1 is worse than today's plans off-peak (+9.0 %): its peak plans must not run all day.

- **Still in the twin:** 13 % of the evening demand starts and 25 % ends inside three junctions. This is corrected only in
  `izmir_twin_v3`. All strategies met the same traffic.

## How this evaluation was made, including mistakes

- The runs were made on `izmir_twin_v2`. The task asked for v3, but v3 did not validate better (ADR 0014).
- The validation of the twin itself still misses its target: GEH < 5 on 38 % of the counted roads in the morning (target
  85 %). The results compare strategies with each other; they do not predict minutes in Izmir.
- While v3 was built, one demand parameter was changed after the validation seeds 3000–3004 had been seen. Fresh seeds
  (3100–3104) were then used once.
- The rule for choosing the ambulance wave was written after 11 of 42 sweep runs, and it did not cover a tie between three
  settings; the smallest was kept.
- The price of the wave for other traffic was promised in the plan. Its table was added to the analysis while the runs were
  going on, before their results were read.
