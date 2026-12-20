# Results v2.0 on the digital twin izmir_twin_v2

**Simulation only.** SUMO digital twin izmir_twin_v2 (simulation), corridor_ai.congestion. 1872 runs, 12 held-out seeds (1000–1011), registered plan: [evaluation_plan.md](../../../docs/congestion/evaluation_plan.md). ± is a 95 % confidence interval. **Bold** changes are clear after Holm's correction (p < 0.05).

## Executive summary

- **Recommended signal strategy: S1 max-pressure.** In the evening peak at 100 % of the estimated demand it changes the total delay by **−23.9 % ± 3.5** against today's assumed plans and by **−6.7 % ± 3.5** against re-timed fixed plans.
- **With bus bays added:** **−28.7 % ± 3.9** against B0.
- **With no left turn at Çankaya added:** **−28.0 % ± 4.5** against B0.
- **With both street works added:** **−32.4 % ± 4.2** against B0.
- **Better fixed plans alone (B1):** **−18.4 % ± 1.9**.
- **Morning peak:** **−9.6 % ± 4.0** against B0 and −1.1 % ± 2.5 against B1. Changes that are not bold are not clear.
- **It needs working detectors:** −17.0 % ± 14.8 with 10 % of the detectors dead and −6.2 % ± 15.0 with 30 % of the detectors dead, against B0.
- **Ambulance, green wave on B0 today's plans (assumed):** **−45.4 % ± 2.0**; that is 87 % of what is possible on these streets (−52 %).
- **Ambulance, green wave on S1 max-pressure:** **−34.1 % ± 3.1**; that is 85 % of what is possible on these streets (−40 %).
- **The price:** 31 results are clearly worse than a baseline; they are listed below.
- **Signal safety violations: 0** in 1872 runs.
- Signals do not create capacity. They decide who waits and prevent blocked junctions; demand above capacity stays a queue.

## Scorecard against the proposal

| KPI | Target | Signals alone | Status | With street works | Conditions |
| --- | --- | --- | --- | --- | --- |
| Average travel time (peak) | 24.5 → 17 min (−30.6 %) | −11.6 % ± 5.0 | partial | bus bays: −11.7 % ± 4.0 (partial); no left turn at Çankaya: −8.8 % ± 5.2 (partial); both street works: −11.7 % ± 5.6 (partial) | s1_acyclic against b0, pm_peak_100, 12 seeds, simulation |
| Waiting time at the intersections | 85 → 55 s (−35.3 %) | +19.4 % ± 5.0 | **not met** | bus bays: +20.5 % ± 6.5 (**not met**); no left turn at Çankaya: +14.8 % ± 7.0 (**not met**); both street works: +13.5 % ± 4.8 (**not met**) | s1_acyclic against b0, pm_peak_100, 12 seeds, simulation |
| CO₂ emissions | 185 → 148 g/km (−20.0 %) | −13.9 % ± 2.5 | partial | bus bays: −14.4 % ± 2.7 (partial); no left turn at Çankaya: −16.0 % ± 2.9 (partial); both street works: −16.4 % ± 3.3 (partial) | s1_acyclic against b0, pm_peak_100, 12 seeds, simulation |
| Emergency vehicle travel time | 12 → 4.5 min, at least −50 % | −47.0 % ± 1.9 | partial | – | s1_acyclic with green wave against b0 without, pm_peak_100, 12 seeds, simulation |
| Edge inference latency | under 85 ms | p95 15.7 to 19.8 ms, by runtime | partial | – | benchmark of 2026-12-18, development Mac (Apple M-series), not the edge device; Jetson pending |
| Signal safety violations | 0 | 0 | met | – | all 1872 evaluation runs, simulation |
| Fail-safe response | under 35 ms | pending: Tolga (hardware) | pending | – | – |
| Queueing, Webster from field values, CAPEX/OPEX | analysis report | pending: Ayça | pending | – | – |

*Met* = the target change is reached and clear; *partial* = clear, in the right direction, below the target. The proposal's absolute values (24.5 min, 85 s, 185 g/km) were assumptions; the relative change is compared.

## All strategies, evening and morning peak

![delay vs b0](figures/delay_vs_b0.png)

*Total delay of every strategy against today's plans. Blue: the recommended signal strategy. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Whiskers: 95 % CI.*

![throughput vs b0](figures/throughput_vs_b0.png)

*Finished trips per hour of every strategy against today's plans (more is better), in the order of the delay chart. Blue: the recommended signal strategy. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Whiskers: 95 % CI.*

### Evening peak, 100 % demand (estimated)

| Strategy | Total delay (veh-h) | vs B0 | vs B1 | Finished trips/h | Route time / free flow | Delay at pilots (s) | Blocked greens (h) | Side streets p95 (s) | CO₂ (g/km) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1 max-pressure | 2,838 ± 183 | **−23.9 % ± 3.5** | **−6.7 % ± 3.5** | 11,709 | 2.72 | 39 | 6.3 | 567 | 423 |
| S1 max-pressure + gating | 2,888 ± 180 | **−22.6 % ± 3.4** | −5.1 % ± 3.8 | 11,684 | 2.82 | 38 | 6.3 | 644 | 424 |
| B1 re-timed fixed plans | 3,042 ± 112 | **−18.4 % ± 1.9** | – | 11,432 | 2.66 | 28 | 5.2 | 243 | 442 |
| S1 max-pressure + spillback guard | 3,049 ± 242 | **−18.3 % ± 4.6** | +0.2 % ± 5.7 | 11,641 | 2.81 | 39 | 7.3 | 490 | 430 |
| S1 max-pressure + spillback guard + gating | 3,182 ± 233 | **−14.7 % ± 5.1** | +4.6 % ± 6.3 | 11,460 | 2.89 | 40 | 7.6 | 577 | 439 |
| B2 vehicle-actuated | 3,263 ± 75 | **−12.5 % ± 2.9** | **+7.3 % ± 3.2** | 11,565 | 2.49 | 26 | 7.4 | 515 | 439 |
| S1 max-pressure, fixed order | 3,293 ± 147 | **−11.7 % ± 3.1** | **+8.3 % ± 4.1** | 11,447 | 2.73 | 41 | 8.0 | 468 | 448 |
| S3 without spillback penalty | 3,406 ± 139 | **−8.7 % ± 3.8** | **+12.0 % ± 4.7** | 11,105 | 3.33 | 48 | 5.5 | 247 | 481 |
| S3 congestion-aware MARL | 3,532 ± 177 | −5.3 % ± 5.1 | **+16.1 % ± 5.4** | 10,995 | 3.35 | 48 | 5.7 | 339 | 491 |
| B2 vehicle-actuated (six pilots only) | 3,626 ± 107 | −2.8 % ± 1.5 | **+19.2 % ± 2.4** | 10,858 | 2.99 | 24 | 9.3 | 344 | 484 |
| S3 without curriculum | 3,637 ± 134 | −2.5 % ± 5.0 | **+19.6 % ± 5.4** | 10,961 | 3.17 | 40 | 6.0 | 358 | 484 |
| S1 max-pressure (six pilots only) | 3,654 ± 137 | −2.0 % ± 1.7 | **+20.1 % ± 3.3** | 10,834 | 2.99 | 26 | 9.3 | 330 | 485 |
| B1 re-timed fixed plans (six pilots only) | 3,698 ± 104 | −0.8 % ± 1.8 | **+21.6 % ± 2.7** | 10,804 | 3.17 | 35 | 9.4 | 380 | 492 |
| B0 today's plans (assumed) | 3,730 ± 104 | – | **+22.6 % ± 2.4** | 10,794 | 3.07 | 33 | 9.5 | 334 | 491 |
| S1 max-pressure, fixed order (six pilots only) | 3,749 ± 129 | +0.5 % ± 1.8 | **+23.3 % ± 3.1** | 10,781 | 2.99 | 29 | 9.5 | 345 | 491 |
| S3 with queue reward | 3,829 ± 228 | +2.7 % ± 5.5 | **+25.9 % ± 7.7** | 10,844 | 3.10 | 43 | 5.9 | 213 | 504 |
| S2 DQN (v1.0 method) | 4,023 ± 192 | +7.9 % ± 4.8 | **+32.3 % ± 5.8** | 10,831 | 3.44 | 52 | 5.1 | 194 | 512 |
| S3 without hold | 4,086 ± 117 | **+9.6 % ± 2.9** | **+34.3 % ± 4.2** | 10,563 | 4.05 | 77 | 7.4 | 264 | 533 |
| S2 IPPO | 4,414 ± 122 | **+18.4 % ± 2.8** | **+45.1 % ± 4.3** | 10,210 | 3.86 | 52 | 9.1 | 219 | 551 |

### Morning peak, 100 % demand (counted)

| Strategy | Total delay (veh-h) | vs B0 | vs B1 | Finished trips/h | Route time / free flow | Delay at pilots (s) | Blocked greens (h) | Side streets p95 (s) | CO₂ (g/km) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1 max-pressure | 2,015 ± 86 | **−9.6 % ± 4.0** | −1.1 % ± 2.5 | 11,524 | 1.96 | 33 | 4.7 | 451 | 371 |
| B1 re-timed fixed plans | 2,038 ± 69 | **−8.6 % ± 2.8** | – | 11,470 | 2.27 | 37 | 3.1 | 141 | 378 |
| B2 vehicle-actuated (six pilots only) | 2,084 ± 59 | **−6.5 % ± 3.1** | +2.3 % ± 2.0 | 11,494 | 2.00 | 27 | 4.8 | 291 | 379 |
| S1 max-pressure (six pilots only) | 2,105 ± 75 | **−5.6 % ± 2.5** | +3.3 % ± 2.0 | 11,474 | 1.98 | 29 | 4.8 | 223 | 381 |
| S1 max-pressure, fixed order (six pilots only) | 2,192 ± 73 | −1.7 % ± 3.0 | **+7.6 % ± 1.8** | 11,403 | 1.96 | 31 | 5.2 | 223 | 386 |
| B1 re-timed fixed plans (six pilots only) | 2,209 ± 106 | −0.9 % ± 3.8 | **+8.4 % ± 3.1** | 11,380 | 2.26 | 39 | 4.9 | 302 | 390 |
| B0 today's plans (assumed) | 2,229 ± 88 | – | **+9.4 % ± 3.1** | 11,353 | 2.03 | 33 | 5.1 | 255 | 386 |
| S1 max-pressure, fixed order | 2,448 ± 112 | **+9.8 % ± 4.4** | **+20.1 % ± 4.1** | 11,130 | 2.19 | 32 | 6.4 | 347 | 402 |
| S2 IPPO | 2,624 ± 108 | **+17.7 % ± 4.6** | **+28.8 % ± 4.9** | 11,022 | 2.88 | 56 | 4.5 | 179 | 422 |
| S3 congestion-aware MARL | 2,669 ± 184 | **+19.7 % ± 7.8** | **+31.0 % ± 7.7** | 10,765 | 3.09 | 49 | 5.1 | 164 | 435 |
| B2 vehicle-actuated | 2,762 ± 109 | **+23.9 % ± 4.6** | **+35.5 % ± 4.4** | 10,946 | 2.48 | 29 | 7.6 | 423 | 431 |
| S2 DQN (v1.0 method) | 3,348 ± 157 | **+50.2 % ± 7.3** | **+64.3 % ± 6.6** | 10,412 | 3.01 | 57 | 4.7 | 183 | 477 |

### Other scenarios: total delay against B0

| Strategy | Evening peak, 110 % | Evening peak, 120 % | Evening peak with an incident | Event on the Kordon | Off-peak |
| --- | --- | --- | --- | --- | --- |
| S1 max-pressure | **−12.4 % ± 2.4** | **−8.0 % ± 1.4** | **−26.7 % ± 3.0** | **−20.1 % ± 2.7** | **−11.3 % ± 2.2** |
| B1 re-timed fixed plans | **−11.6 % ± 1.3** | **−8.2 % ± 2.1** | **−18.2 % ± 1.9** | **−12.4 % ± 2.6** | **+10.8 % ± 3.5** |
| B2 vehicle-actuated | **−13.0 % ± 2.3** | **−11.0 % ± 1.9** | **−7.2 % ± 3.7** | **−5.6 % ± 2.9** | **−10.1 % ± 1.9** |
| S1 max-pressure, fixed order | **−7.6 % ± 1.2** | **−3.3 % ± 1.2** | **−17.3 % ± 1.6** | **−9.3 % ± 1.7** | **−9.3 % ± 2.1** |
| S3 congestion-aware MARL | −2.8 % ± 3.9 | −3.4 % ± 3.4 | −8.9 % ± 6.4 | −7.5 % ± 5.2 | −7.4 % ± 4.7 |
| B2 vehicle-actuated (six pilots only) | −1.5 % ± 1.3 | −1.2 % ± 1.2 | −2.6 % ± 2.5 | −2.2 % ± 1.2 | **−10.7 % ± 1.8** |
| S1 max-pressure (six pilots only) | −1.3 % ± 1.0 | −1.3 % ± 1.2 | −3.8 % ± 2.4 | −1.2 % ± 1.0 | **−12.0 % ± 1.9** |
| B1 re-timed fixed plans (six pilots only) | +0.6 % ± 1.1 | +0.1 % ± 1.0 | −1.5 % ± 2.0 | +0.1 % ± 1.1 | −2.7 % ± 2.0 |
| S1 max-pressure, fixed order (six pilots only) | −0.2 % ± 0.7 | −0.9 % ± 1.0 | −0.9 % ± 1.9 | +0.2 % ± 1.8 | **−12.3 % ± 1.8** |
| S2 DQN (v1.0 method) | +5.7 % ± 3.0 | **+4.8 % ± 2.3** | **+6.6 % ± 3.4** | **+10.6 % ± 2.9** | **+81.1 % ± 6.8** |
| S2 IPPO | **+15.4 % ± 3.0** | **+12.1 % ± 2.5** | **+18.1 % ± 3.2** | **+24.0 % ± 3.2** | −2.2 % ± 5.1 |

## Street works

![measures vs b0](figures/measures_vs_b0.png)

*Signals and street works: total delay against B0 on today's streets. Blue: the recommended signal strategy. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Whiskers: 95 % CI.*

### Evening peak, 100 % demand (estimated)

| Strategy | Total delay (veh-h) | vs B0 | vs B1 | Finished trips/h | Route time / free flow | Delay at pilots (s) | Blocked greens (h) | Side streets p95 (s) | CO₂ (g/km) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1 max-pressure + both street works | 2,522 ± 226 | **−32.4 % ± 4.2** | **−17.1 % ± 4.4** | 11,856 | 2.72 | 38 | 5.8 | 562 | 410 |
| S1 max-pressure + bus bays | 2,657 ± 218 | **−28.7 % ± 3.9** | **−12.6 % ± 4.7** | 11,784 | 2.72 | 40 | 6.1 | 627 | 420 |
| S1 max-pressure + no left turn at Çankaya | 2,684 ± 240 | **−28.0 % ± 4.5** | **−11.8 % ± 5.4** | 11,785 | 2.81 | 38 | 5.7 | 568 | 413 |
| B1 re-timed fixed plans + both street works | 2,719 ± 127 | **−27.1 % ± 2.3** | **−10.6 % ± 1.8** | 11,573 | 2.36 | 26 | 4.8 | 252 | 437 |
| B1 re-timed fixed plans + bus bays | 2,803 ± 115 | **−24.9 % ± 2.0** | **−7.9 % ± 3.2** | 11,565 | 2.44 | 25 | 4.9 | 267 | 442 |
| S1 max-pressure | 2,838 ± 183 | **−23.9 % ± 3.5** | **−6.7 % ± 3.5** | 11,709 | 2.72 | 39 | 6.3 | 567 | 423 |
| B1 re-timed fixed plans + no left turn at Çankaya | 2,949 ± 113 | **−20.9 % ± 1.9** | **−3.0 % ± 1.3** | 11,449 | 2.46 | 27 | 5.0 | 225 | 437 |
| B1 re-timed fixed plans | 3,042 ± 112 | **−18.4 % ± 1.9** | – | 11,432 | 2.66 | 28 | 5.2 | 243 | 442 |
| B0 today's plans (assumed) + both street works | 3,517 ± 139 | **−5.7 % ± 1.9** | **+15.6 % ± 3.4** | 10,851 | 3.09 | 34 | 9.2 | 365 | 484 |
| B0 today's plans (assumed) + no left turn at Çankaya | 3,616 ± 142 | **−3.0 % ± 2.2** | **+18.9 % ± 4.1** | 10,821 | 3.19 | 35 | 9.0 | 340 | 486 |
| B0 today's plans (assumed) + bus bays | 3,647 ± 122 | **−2.2 % ± 1.6** | **+19.9 % ± 3.5** | 10,802 | 3.01 | 32 | 9.6 | 349 | 490 |
| B0 today's plans (assumed) | 3,730 ± 104 | – | **+22.6 % ± 2.4** | 10,794 | 3.07 | 33 | 9.5 | 334 | 491 |

### Morning peak, 100 % demand (counted)

| Strategy | Total delay (veh-h) | vs B0 | vs B1 | Finished trips/h | Route time / free flow | Delay at pilots (s) | Blocked greens (h) | Side streets p95 (s) | CO₂ (g/km) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1 max-pressure + both street works | 1,531 ± 60 | **−31.3 % ± 2.7** | **−24.9 % ± 1.8** | 11,819 | 1.85 | 32 | 3.3 | 372 | 338 |
| B1 re-timed fixed plans + both street works | 1,663 ± 66 | **−25.4 % ± 3.3** | **−18.4 % ± 2.4** | 11,657 | 1.84 | 29 | 2.7 | 150 | 360 |
| S1 max-pressure + no left turn at Çankaya | 1,665 ± 80 | **−25.3 % ± 3.5** | **−18.3 % ± 2.3** | 11,728 | 2.04 | 32 | 3.2 | 406 | 348 |
| S1 max-pressure + bus bays | 1,727 ± 65 | **−22.5 % ± 2.9** | **−15.2 % ± 2.3** | 11,707 | 1.85 | 34 | 4.2 | 413 | 351 |
| B1 re-timed fixed plans + bus bays | 1,753 ± 66 | **−21.3 % ± 2.3** | **−14.0 % ± 1.7** | 11,641 | 1.87 | 32 | 2.9 | 142 | 364 |
| B0 today's plans (assumed) + both street works | 1,888 ± 84 | **−15.3 % ± 3.5** | **−7.3 % ± 2.2** | 11,487 | 1.97 | 35 | 4.3 | 266 | 370 |
| B1 re-timed fixed plans + no left turn at Çankaya | 1,897 ± 82 | **−14.9 % ± 4.0** | **−6.9 % ± 2.4** | 11,521 | 2.06 | 29 | 2.9 | 169 | 371 |
| S1 max-pressure | 2,015 ± 86 | **−9.6 % ± 4.0** | −1.1 % ± 2.5 | 11,524 | 1.96 | 33 | 4.7 | 451 | 371 |
| B1 re-timed fixed plans | 2,038 ± 69 | **−8.6 % ± 2.8** | – | 11,470 | 2.27 | 37 | 3.1 | 141 | 378 |
| B0 today's plans (assumed) + no left turn at Çankaya | 2,047 ± 138 | **−8.2 % ± 6.8** | +0.5 % ± 6.6 | 11,433 | 2.14 | 35 | 4.4 | 314 | 381 |
| B0 today's plans (assumed) + bus bays | 2,067 ± 83 | **−7.3 % ± 2.5** | +1.5 % ± 2.1 | 11,435 | 1.95 | 33 | 5.2 | 307 | 375 |
| B0 today's plans (assumed) | 2,229 ± 88 | – | **+9.4 % ± 3.1** | 11,353 | 2.03 | 33 | 5.1 | 255 | 386 |

## Network, routes and intersections

![accumulation](figures/accumulation.png)

*Vehicles in the network. Above the dashed line the network lets fewer vehicles through. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Mean of the seeds.*

![spillback map](figures/spillback_map.png)

*Green time blocked by a full street, per light, pm_peak_100. The circle area is the time. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Mean of the seeds.*

![routes](figures/routes.png)

*Travel time on the named routes, pm_peak_100. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Mean of the seeds.*

![los pm peak 100](figures/los_pm_peak_100.png)

*Control delay per vehicle and level of service (HCM, A best, F worst) at the six pilots, peak hour of pm_peak_100. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Mean of the seeds.*

![los am peak 100](figures/los_am_peak_100.png)

*Control delay per vehicle and level of service (HCM, A best, F worst) at the six pilots, peak hour of am_peak_100. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Mean of the seeds.*

## What gets worse with the package

- Control delay at the six pilots, pm_peak_100, against B0: **+19.4 % ± 5.0**
- Control delay at the six pilots, pm_peak_100, against B1: **+39.4 % ± 8.5**
- Green blocked by a full street, pm_peak_100, against B1: **+19.8 % ± 7.7**
- Side streets: 95th percentile delay, pm_peak_100, against B1: **+133.4 % ± 44.9**
- Longest red with a waiting vehicle, pm_peak_100, against B0: **+29.2 % ± 0.8**
- Green blocked by a full street, am_peak_100, against B1: **+49.1 % ± 9.1**
- Side streets: 95th percentile delay, am_peak_100, against B1: **+219.7 % ± 81.9**
- Longest red with a waiting vehicle, am_peak_100, against B0: **+28.9 % ± 1.1**
- Longest red with a waiting vehicle, am_peak_100, against B1: **+27.7 % ± 1.1**
- Control delay at the six pilots, pm_peak_110, against B0: **+21.2 % ± 6.6**
- Green blocked by a full street, pm_peak_110, against B1: **+34.7 % ± 4.5**
- Side streets: 95th percentile delay, pm_peak_110, against B1: **+109.4 % ± 41.6**
- Longest red with a waiting vehicle, pm_peak_110, against B0: **+29.2 % ± 0.8**
- Control delay at the six pilots, pm_peak_120, against B0: **+23.0 % ± 7.0**
- Green blocked by a full street, pm_peak_120, against B1: **+40.9 % ± 4.6**
- Side streets: 95th percentile delay, pm_peak_120, against B1: **+178.0 % ± 56.9**
- Longest red with a waiting vehicle, pm_peak_120, against B0: **+29.2 % ± 0.8**
- Vehicles removed from a jam by the simulator, pm_peak_120, against B1: **+113.4 % ± 34.9**
- Control delay at the six pilots, pm_incident, against B0: **+12.9 % ± 5.2**
- Control delay at the six pilots, pm_incident, against B1: **+44.5 % ± 7.1**
- Green blocked by a full street, pm_incident, against B1: **+16.8 % ± 6.3**
- Side streets: 95th percentile delay, pm_incident, against B1: **+93.7 % ± 28.2**
- Longest red with a waiting vehicle, pm_incident, against B0: **+29.6 % ± 0.0**
- Green blocked by a full street, event_kordon, against B1: **+25.6 % ± 9.1**
- Side streets: 95th percentile delay, event_kordon, against B0: **+54.3 % ± 20.4**
- Side streets: 95th percentile delay, event_kordon, against B1: **+77.0 % ± 35.9**
- Longest red with a waiting vehicle, event_kordon, against B0: **+29.6 % ± 0.0**
- Side streets: 95th percentile delay, offpeak, against B0: **+47.8 % ± 8.7**
- Side streets: 95th percentile delay, offpeak, against B1: **+52.2 % ± 8.5**
- Longest red with a waiting vehicle, offpeak, against B0: **+28.1 % ± 1.4**
- Longest red with a waiting vehicle, offpeak, against B1: **+33.0 % ± 1.5**

With bus bays:

- Named routes: 90th percentile / free flow, pm_peak_100, against B1: **+23.0 % ± 9.3**
- ESHOT bus travel time, pm_peak_100, against B1: **+54.5 % ± 6.2**
- Control delay at the six pilots, pm_peak_100, against B0: **+20.5 % ± 6.5**
- Control delay at the six pilots, pm_peak_100, against B1: **+40.6 % ± 12.0**
- Green blocked by a full street, pm_peak_100, against B1: **+16.1 % ± 8.2**
- Side streets: 95th percentile delay, pm_peak_100, against B0: **+87.8 % ± 38.9**
- Side streets: 95th percentile delay, pm_peak_100, against B1: **+158.0 % ± 41.3**
- Longest red with a waiting vehicle, pm_peak_100, against B0: **+28.9 % ± 1.1**
- Green blocked by a full street, am_peak_100, against B1: **+34.9 % ± 6.1**
- Side streets: 95th percentile delay, am_peak_100, against B1: **+193.1 % ± 70.8**
- Longest red with a waiting vehicle, am_peak_100, against B0: **+28.9 % ± 1.1**
- Longest red with a waiting vehicle, am_peak_100, against B1: **+27.7 % ± 1.1**

With no left turn at Çankaya:

- Named routes: 90th percentile / free flow, pm_peak_100, against B1: **+16.5 % ± 9.2**
- Control delay at the six pilots, pm_peak_100, against B0: **+14.8 % ± 7.0**
- Control delay at the six pilots, pm_peak_100, against B1: **+34.0 % ± 11.1**
- Side streets: 95th percentile delay, pm_peak_100, against B1: **+133.6 % ± 46.6**
- Longest red with a waiting vehicle, pm_peak_100, against B0: **+28.9 % ± 1.1**
- Side streets: 95th percentile delay, am_peak_100, against B1: **+187.8 % ± 47.1**
- Longest red with a waiting vehicle, am_peak_100, against B0: **+28.9 % ± 1.1**
- Longest red with a waiting vehicle, am_peak_100, against B1: **+27.7 % ± 1.1**

With both street works:

- Named routes: 90th percentile / free flow, pm_peak_100, against B1: **+18.1 % ± 12.7**
- ESHOT bus travel time, pm_peak_100, against B1: **+36.3 % ± 7.4**
- Control delay at the six pilots, pm_peak_100, against B0: **+13.5 % ± 4.8**
- Control delay at the six pilots, pm_peak_100, against B1: **+32.5 % ± 9.6**
- Side streets: 95th percentile delay, pm_peak_100, against B1: **+131.1 % ± 37.7**
- Longest red with a waiting vehicle, pm_peak_100, against B0: **+29.2 % ± 0.8**
- Side streets: 95th percentile delay, am_peak_100, against B0: **+46.2 % ± 24.9**
- Side streets: 95th percentile delay, am_peak_100, against B1: **+164.1 % ± 72.9**
- Longest red with a waiting vehicle, am_peak_100, against B0: **+28.9 % ± 1.1**
- Longest red with a waiting vehicle, am_peak_100, against B1: **+27.7 % ± 1.1**

## Ablations: one change at a time

Total delay, evening peak, 100 % demand (estimated). A positive change means that the change makes it worse.

| Strategy | Changed | Total delay against it | p (Holm) |
| --- | --- | --- | --- |
| S1 max-pressure | perimeter gating added | +1.8 % ± 2.1 | 0.354 |
| S1 max-pressure | spillback guard added | +7.4 % ± 6.3 | 0.128 |
| S1 max-pressure + spillback guard | perimeter gating added | +4.4 % ± 3.5 | 0.115 |
| S3 congestion-aware MARL | no demand curriculum | +3.0 % ± 3.6 | 0.354 |
| S3 congestion-aware MARL | no minimum hold | **+15.7 % ± 5.8** | < 0.001 |
| S3 congestion-aware MARL | no spillback penalty | −3.6 % ± 7.1 | 0.354 |
| S3 congestion-aware MARL | queue reward instead of pressure | +8.4 % ± 10.3 | 0.354 |

## The primary result without seeds 1000, 1001, 1002

An earlier camera scenario had already run on seeds 1000, 1001, 1002 (see the plan). Without them, the total delay on 9 seeds changes as follows; p is not corrected.

| Strategy | Against | Total delay | p |
| --- | --- | --- | --- |
| S1 max-pressure | B0 today's plans (assumed) | −25.9 % ± 2.9 | < 0.001 |
| S1 max-pressure | B1 re-timed fixed plans | −8.2 % ± 4.1 | 0.002 |
| B1 re-timed fixed plans | B0 today's plans (assumed) | −19.3 % ± 2.2 | < 0.001 |

## Robustness of the package

![robustness](figures/robustness.png)

*S1 max-pressure under disturbed conditions, pm_peak_100. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Whiskers: 95 % CI.*

| Case | vs B0 | vs B1 | vs itself undisturbed |
| --- | --- | --- | --- |
| demand 80 % | **−26.5 % ± 4.1** | **−12.3 % ± 4.1** | **−70.8 % ± 6.0** |
| demand 90 % | **−41.6 % ± 5.7** | **−20.9 % ± 4.9** | **−53.2 % ± 5.4** |
| demand 110 % | **−11.2 % ± 1.8** | −0.5 % ± 1.6 | **+68.2 % ± 8.2** |
| demand 120 % | **−5.2 % ± 1.7** | +0.9 % ± 1.7 | **+135.7 % ± 7.1** |
| 10 % of the detectors dead | −17.0 % ± 14.8 | +1.8 % ± 18.1 | +9.1 % ± 19.8 |
| 30 % of the detectors dead | −6.2 % ± 15.0 | +15.1 % ± 18.2 | +23.3 % ± 20.0 |
| counts ±20 % noisy | **−21.8 % ± 3.6** | −4.1 % ± 3.2 | +2.8 % ± 3.4 |
| counts off by up to ±30 % per lane | **−21.5 % ± 3.7** | −3.8 % ± 2.8 | **+3.1 % ± 2.1** |
| central link lost in mid-peak | **−18.8 % ± 2.7** | −0.4 % ± 2.9 | **+6.7 % ± 2.3** |

## Emergency vehicles

![green wave](figures/green_wave.png)

*Emergency green wave. The ceiling is the same trip on nearly empty streets with every light already green; 'yield' assumes that drivers make way. Source: SUMO digital twin izmir_twin_v2 (simulation), 12 seeds 1000–1011, 90 min after a 30-min warm-up. Whiskers: 95 % CI.*

| Scenario | Signals | Variant | Without (s) | With (s) | Change | Ceiling | Share of ceiling | ≥ 50 %? | Not arrived |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| am_peak_100 | B0 today's plans (assumed) | drivers yield | 571 | 461 | **−19.2 % ± 10.8** | −56 % | 34 % | no | 0 |
| am_peak_100 | B0 today's plans (assumed) | green wave | 571 | 316 | **−44.6 % ± 2.0** | −51 % | 88 % | no | 0 |
| am_peak_100 | B0 today's plans (assumed) | green wave, drivers yield | 571 | 294 | **−48.4 % ± 3.8** | −56 % | 87 % | no | 0 |
| am_peak_100 | S1 max-pressure | drivers yield | 497 | 429 | −13.7 % ± 14.5 | −49 % | 28 % | no | 1 |
| am_peak_100 | S1 max-pressure | green wave | 497 | 313 | **−37.0 % ± 2.7** | −44 % | 85 % | no | 0 |
| am_peak_100 | S1 max-pressure | green wave, drivers yield | 497 | 285 | **−42.6 % ± 4.2** | −49 % | 87 % | no | 0 |
| offpeak | B0 today's plans (assumed) | drivers yield | 557 | 335 | **−39.8 % ± 3.7** | −55 % | 73 % | no | 0 |
| offpeak | B0 today's plans (assumed) | green wave | 557 | 287 | **−48.5 % ± 2.1** | −50 % | 98 % | no | 0 |
| offpeak | B0 today's plans (assumed) | green wave, drivers yield | 557 | 328 | **−41.0 % ± 17.9** | −55 % | 75 % | no | 0 |
| offpeak | S1 max-pressure | drivers yield | 468 | 305 | **−34.8 % ± 5.2** | −46 % | 76 % | no | 0 |
| offpeak | S1 max-pressure | green wave | 468 | 292 | **−37.6 % ± 2.6** | −40 % | 94 % | no | 0 |
| offpeak | S1 max-pressure | green wave, drivers yield | 468 | 277 | **−40.7 % ± 4.0** | −46 % | 88 % | no | 0 |
| pm_peak_100 | B0 today's plans (assumed) | drivers yield | 583 | 411 | **−29.4 % ± 6.8** | −57 % | 52 % | no | 0 |
| pm_peak_100 | B0 today's plans (assumed) | green wave | 583 | 318 | **−45.4 % ± 2.0** | −52 % | 87 % | no | 0 |
| pm_peak_100 | B0 today's plans (assumed) | green wave, drivers yield | 583 | 339 | **−41.8 % ± 5.8** | −57 % | 74 % | no | 0 |
| pm_peak_100 | S1 max-pressure | drivers yield | 469 | 413 | −11.8 % ± 19.1 | −46 % | 26 % | no | 0 |
| pm_peak_100 | S1 max-pressure | green wave | 469 | 309 | **−34.1 % ± 3.1** | −40 % | 85 % | no | 0 |
| pm_peak_100 | S1 max-pressure | green wave, drivers yield | 469 | 297 | **−36.6 % ± 4.6** | −46 % | 80 % | no | 0 |

`yield` variants assume that drivers make way (ASSUMPTION) and have their own ceiling.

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

## Full data

`results.json`, `tables/strategies.csv`, `tables/measures.csv`, `tables/los_approaches.csv`. Every metric has its mean, interval, effect size, p-values and verdict against B0 and B1.
