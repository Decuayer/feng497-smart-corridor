# Results v1.0: digital twin izmir_twin_v1

> **Simulation only.** SUMO digital twin of the Alsancak–Konak corridor (OSM network, IZUM-calibrated demand at a network-capacity factor, estimated Webster signal plans, not field plans). Numbers are relative results on this model, not measurements in Izmir.

Built by `python -m corridor_ai.reporting.results_v1_0` from `ai/runs/eval/v1_0/` and `ai/runs/emergency/izmir_twin_v1/gw_v1_0/`. Held-out seeds 1000–1009 (n = 10), 60 min after a 300 s warm-up. DQN and IPPO rows are the mean of three training seeds (0, 1, 2) per held-out seed. Webster uses the saturation flow that was best on training seeds 0–4 per scenario: base_1.0 1600 veh/h/lane, base_1.5 1800 veh/h/lane, am_peak 1600 veh/h/lane, pm_peak 1800 veh/h/lane, incident 1800 veh/h/lane, camera_calibrated_20261218_midday 1700 veh/h/lane. 95 % CIs from the t-distribution; paired tests on the same seeds.

## In short (for non-experts)

- **What was tested:** four ways of running the 24 traffic lights of the Alsancak–Konak model: today's fixed timing, the classic Webster method, and two learned (AI) controllers, DQN and IPPO, in 480 one-hour simulation runs on traffic the AI had never seen during training. Computer simulation only.
- **Morning peak:** the main AI controller (DQN) cut the average waiting at lights by 12.4 % and the travel time by 3.6 % compared with fixed timing. The proposal aimed for 35.3 % and 30.6 %: the direction is right and the effect is statistically clear, but it is much smaller than planned.
- **Where the AI helps:** waiting clearly lower in Morning peak (IZUM) (-12.4 %), Camera session 2026-12-18 midday (-5.5 %); no clear difference in Base demand ×1.0 (-3.5 %), Base demand ×1.5 (+0.4 %), Evening peak (IZUM) (+5.1 %), Incident (lane blocked) (-7.4 %).
- **Ambulance green wave:** 19.8 % shorter trips through the corridor at normal demand, up to 23.2 % at demand ×1.5 (median over 10 held-out seeds); the target of 50 % was not reached. Even with every light green on an empty road the ambulance cannot be more than 34 % faster at normal demand, so 50 % is out of reach on this route.
- **Safety:** 0 rule violations (minimum/maximum green, yellow, all-red, conflicting greens) in all 480 runs.
- **Scorecard:** 1 met, 5 partly met, 0 not met, 2 pending (owned by other team members). Partly met means: right direction and statistically clear, target missed.
- **Caveat:** the model carries only part of the real counted traffic without gridlock and uses estimated signal plans, so these are relative results on the model, not predictions for Izmir.

## Scorecard against the proposal

Rule, fixed before reading the numbers: **met** = the target change is reached; **partial** = right direction and paired Wilcoxon p < 0.05; **not met** otherwise; **pending** = not measurable here (owner named). Primary AI: DQN (the demo's default).

| KPI | Target | Result | Status |
|---|---|---|---|
| Average travel time (peak) | 24.5 → 17 min (-30.6 %) vs fixed-time | DQN -3.6 % ± 1.7 (p 0.002); IPPO -4.3 % ± 2.1 (p 0.006) vs fixed-time, Morning peak (IZUM) | **partial** |
| Intersection waiting time | 85 → 55 s (-35.3 %) vs fixed-time | DQN -12.4 % ± 6.2 (p 0.004); IPPO -15.5 % ± 7.2 (p 0.004) vs fixed-time, Morning peak (IZUM) | **partial** |
| CO₂ emissions | 185 → 148 g/km (-20.0 %) vs fixed-time | DQN -2.3 % ± 1.1 (p 0.004); IPPO -2.7 % ± 1.3 (p 0.004) vs fixed-time, Morning peak (IZUM) | **partial** |
| Emergency transit over 3 km | 12 → 4.5 min (-62.5 %); at least −50 % | best variant 'combined': −19.8 % median (5.1 → 4.1 min per 3 km, p < 0.001); empty-corridor ceiling 34.0 % | **partial** |
| Edge inference latency | under 85 ms per frame | p95 15.7 ms per frame on the development laptop (Apple M-series, fine-tuned YOLOv8n) | **partial** |
| Fail-safe response | under 35 ms | *in progress: Tolga (hardware/)* | **pending** |
| Signal safety violations | 0 (min green 10 s, max 60 s, yellow 3 s, all-red 1 s, no conflicts) | 0 in all evaluation runs | **met** |
| Queueing, Webster from field values, CAPEX/OPEX | analysis report | *in progress: Ayça (analysis/)* | **pending** |

## Controllers by scenario

### Base demand ×1.0

| Controller | Travel time (s) | min per 3 km | Waiting (s) | Stops | CO₂ (g/km) | Fuel (l/100 km) | Arrived / unfinished | Waiting vs fixed-time | Waiting vs Webster |
|---|---|---|---|---|---|---|---|---|---|
| Fixed-time | 322.4 ± 9.1 | 5.80 ± 0.17 | 71.5 ± 6.5 | 3.77 ± 0.26 | 318.5 ± 6.6 | 13.82 ± 0.29 | 5304 / 650 | — | -1.3 % (p 0.695) |
| Webster | 323.9 ± 10.5 | 5.83 ± 0.22 | 73.2 ± 7.9 | 3.77 ± 0.28 | 320.3 ± 8.7 | 13.90 ± 0.38 | 5305 / 652 | +3.3 % (p 0.695) | — |
| DQN | 318.2 ± 8.0 | 5.71 ± 0.15 | 68.7 ± 5.8 | 3.61 ± 0.20 | 315.7 ± 6.1 | 13.70 ± 0.26 | 5327 / 629 | -3.5 % (p 0.160) | -5.5 % (p 0.105) |
| IPPO | 318.8 ± 7.0 | 5.72 ± 0.14 | 68.8 ± 5.3 | 3.65 ± 0.20 | 316.3 ± 5.7 | 13.73 ± 0.25 | 5321 / 632 | -3.2 % (p 0.131) | -5.4 % (p 0.064) |

### Base demand ×1.5

| Controller | Travel time (s) | min per 3 km | Waiting (s) | Stops | CO₂ (g/km) | Fuel (l/100 km) | Arrived / unfinished | Waiting vs fixed-time | Waiting vs Webster |
|---|---|---|---|---|---|---|---|---|---|
| Fixed-time | 488.0 ± 9.7 | 9.55 ± 0.23 | 193.8 ± 9.7 | 8.78 ± 0.40 | 447.0 ± 7.5 | 19.40 ± 0.33 | 6214 / 1474 | — | -3.5 % (p 0.049) |
| Webster | 492.5 ± 9.1 | 9.69 ± 0.22 | 201.0 ± 9.2 | 8.77 ± 0.34 | 453.2 ± 7.9 | 19.67 ± 0.34 | 6196 / 1512 | +3.8 % (p 0.049) | — |
| DQN | 487.2 ± 9.4 | 9.52 ± 0.23 | 194.4 ± 8.1 | 8.40 ± 0.35 | 446.6 ± 7.5 | 19.38 ± 0.33 | 6183 / 1511 | +0.4 % (p 0.432) | -3.2 % (p 0.010) |
| IPPO | 483.2 ± 10.7 | 9.45 ± 0.26 | 190.2 ± 11.0 | 8.65 ± 0.26 | 443.7 ± 9.8 | 19.26 ± 0.42 | 6226 / 1469 | -1.9 % (p 0.322) | -5.4 % (p 0.002) |

### Morning peak (IZUM)

| Controller | Travel time (s) | min per 3 km | Waiting (s) | Stops | CO₂ (g/km) | Fuel (l/100 km) | Arrived / unfinished | Waiting vs fixed-time | Waiting vs Webster |
|---|---|---|---|---|---|---|---|---|---|
| Fixed-time | 316.4 ± 12.7 | 5.73 ± 0.24 | 67.8 ± 9.1 | 3.69 ± 0.31 | 333.3 ± 9.0 | 14.46 ± 0.39 | 5276 / 591 | — | +7.7 % (p 0.049) |
| Webster | 309.9 ± 12.6 | 5.61 ± 0.24 | 63.4 ± 9.7 | 3.49 ± 0.29 | 329.0 ± 9.2 | 14.27 ± 0.40 | 5292 / 575 | -6.4 % (p 0.049) | — |
| DQN | 305.0 ± 13.9 | 5.51 ± 0.26 | 59.6 ± 10.3 | 3.33 ± 0.34 | 325.6 ± 9.7 | 14.12 ± 0.42 | 5314 / 552 | -12.4 % (p 0.004) | -6.2 % (p 0.020) |
| IPPO | 302.8 ± 14.0 | 5.47 ± 0.26 | 57.5 ± 10.2 | 3.32 ± 0.35 | 324.2 ± 9.9 | 14.06 ± 0.43 | 5321 / 546 | -15.5 % (p 0.004) | -9.5 % (p 0.014) |

### Evening peak (IZUM)

| Controller | Travel time (s) | min per 3 km | Waiting (s) | Stops | CO₂ (g/km) | Fuel (l/100 km) | Arrived / unfinished | Waiting vs fixed-time | Waiting vs Webster |
|---|---|---|---|---|---|---|---|---|---|
| Fixed-time | 391.8 ± 17.9 | 7.21 ± 0.38 | 125.6 ± 15.4 | 5.72 ± 0.49 | 370.8 ± 13.6 | 16.09 ± 0.59 | 5633 / 923 | — | -1.7 % (p 0.322) |
| Webster | 393.3 ± 21.7 | 7.26 ± 0.46 | 128.6 ± 17.6 | 5.69 ± 0.64 | 373.1 ± 17.0 | 16.19 ± 0.74 | 5591 / 956 | +2.6 % (p 0.322) | — |
| DQN | 396.4 ± 20.2 | 7.31 ± 0.42 | 131.1 ± 16.1 | 5.62 ± 0.51 | 373.9 ± 15.5 | 16.22 ± 0.67 | 5581 / 972 | +5.1 % (p 0.557) | +2.7 % (p 0.625) |
| IPPO | 388.5 ± 20.1 | 7.15 ± 0.43 | 123.5 ± 16.9 | 5.64 ± 0.49 | 368.5 ± 14.9 | 15.99 ± 0.65 | 5629 / 929 | -1.7 % (p 0.375) | -3.8 % (p 0.232) |

### Incident (lane blocked)

| Controller | Travel time (s) | min per 3 km | Waiting (s) | Stops | CO₂ (g/km) | Fuel (l/100 km) | Arrived / unfinished | Waiting vs fixed-time | Waiting vs Webster |
|---|---|---|---|---|---|---|---|---|---|
| Fixed-time | 313.1 ± 14.5 | 5.66 ± 0.27 | 64.6 ± 10.6 | 3.61 ± 0.35 | 332.8 ± 11.0 | 14.43 ± 0.48 | 5280 / 585 | — | -2.0 % (p 0.922) |
| Webster | 316.6 ± 17.9 | 5.73 ± 0.33 | 67.2 ± 13.1 | 3.77 ± 0.49 | 335.9 ± 11.4 | 14.57 ± 0.49 | 5268 / 597 | +4.3 % (p 0.922) | — |
| DQN | 306.5 ± 16.8 | 5.54 ± 0.32 | 60.2 ± 12.5 | 3.39 ± 0.39 | 328.3 ± 12.0 | 14.24 ± 0.52 | 5296 / 569 | -7.4 % (p 0.131) | -10.3 % (p 0.037) |
| IPPO | 305.9 ± 12.8 | 5.52 ± 0.24 | 58.8 ± 9.4 | 3.43 ± 0.32 | 328.1 ± 9.6 | 14.23 ± 0.42 | 5314 / 551 | -8.7 % (p 0.049) | -11.2 % (p 0.010) |

### Camera session 2026-12-18 midday

| Controller | Travel time (s) | min per 3 km | Waiting (s) | Stops | CO₂ (g/km) | Fuel (l/100 km) | Arrived / unfinished | Waiting vs fixed-time | Waiting vs Webster |
|---|---|---|---|---|---|---|---|---|---|
| Fixed-time | 306.7 ± 5.3 | 5.59 ± 0.10 | 63.6 ± 3.8 | 3.39 ± 0.16 | 311.1 ± 4.8 | 13.50 ± 0.21 | 5410 / 594 | — | -1.6 % (p 0.492) |
| Webster | 308.2 ± 8.0 | 5.62 ± 0.15 | 65.2 ± 5.7 | 3.40 ± 0.20 | 312.6 ± 7.4 | 13.56 ± 0.32 | 5406 / 596 | +2.6 % (p 0.492) | — |
| DQN | 302.3 ± 7.1 | 5.51 ± 0.13 | 60.2 ± 5.3 | 3.22 ± 0.18 | 308.2 ± 6.3 | 13.37 ± 0.27 | 5421 / 580 | -5.5 % (p 0.037) | -7.3 % (p 0.027) |
| IPPO | 304.0 ± 9.3 | 5.54 ± 0.18 | 61.3 ± 6.9 | 3.31 ± 0.24 | 309.3 ± 7.6 | 13.42 ± 0.33 | 5420 / 582 | -4.0 % (p 0.322) | -6.0 % (p 0.105) |

## Emergency green corridor (held-out seeds)

Variants were chosen on training seeds 2000–2009 (`gw_v1_0/kept.json`: a variant is kept when it adds at least 0.5 points of median improvement and still recovers at least 90 % of the releases within 180 s), then run once on held-out seeds 1000–1009 at demand ×1.0 and ×1.5. 10 EVs per run; EVs obey red lights; other drivers do not yield (ASSUMPTION).

| Variant | Demand | EVs | Transit without → with (median, s) | min per 3 km | Saved | Wilcoxon p |
|---|---|---|---|---|---|---|
| reference: look-ahead 2, controlled lights, hold <= 90 s, no spillback guard | ×1 | 69 | 430 → 386 | 5.1 → 4.6 | **10.2 %** | < 0.001 |
| reference: look-ahead 2, controlled lights, hold <= 90 s, no spillback guard | ×1.5 | 65 | 754 → 624 | 9.0 → 7.5 | **17.2 %** | < 0.001 |
| eta_margin_6: ETA lead: 6 s safety margin (3 s) | ×1 | 69 | 430 → 374 | 5.1 → 4.5 | **13.0 %** | < 0.001 |
| eta_margin_6: ETA lead: 6 s safety margin (3 s) | ×1.5 | 65 | 754 → 603 | 9.0 → 7.2 | **20.0 %** | < 0.001 |
| preclear_all_11: pre-clear all 11 lights of the route | ×1 | 69 | 430 → 358 | 5.1 → 4.3 | **16.7 %** | < 0.001 |
| preclear_all_11: pre-clear all 11 lights of the route | ×1.5 | 64 | 754 → 616 | 9.0 → 7.4 | **18.3 %** | < 0.001 |
| combined: all kept variants together | ×1 | 69 | 430 → 345 | 5.1 → 4.1 | **19.8 %** | < 0.001 |
| combined: all kept variants together | ×1.5 | 65 | 754 → 579 | 9.0 → 6.9 | **23.2 %** | < 0.001 |

The ≥ 50 % target is **not reached**: the best held-out result is 23.2 %.

**Ceiling (empty corridor).** The combined variant on a near-empty network (demand ×0.01, same held-out seeds, 69 EVs) needs 284 s (median; 358 s without the green wave). No signal strategy can beat that, so against the no-preemption transit the most this route allows is 34.0 % at ×1, 62.3 % at ×1.5. At normal demand the 50 % target is therefore out of reach on this route with these speed limits, whatever the lights do.

## Camera session 2026-12-18 12:00 (live data → twin demand)

Tekel Meydanı camera, session `20261218T0900Z_midday`, 3 bins of 5 min (filled from the session mean: [2]). The counts set the demand on the two twin edges the camera sees (10 % of the entering demand); the rest is the IZUM profile (ADR 0008). They never choose a signal (ADR 0006). GEH < 5 in **39 %** of the edge-bins over seeds 1000, 1001, 1002.

| Twin edge | Counted (veh/h, mean) | Twin (veh/h, mean) | Bins with GEH < 5 |
|---|---|---|---|
| 1304275014 | 344 | 980 | 0 / 9 |
| 634192220 | 184 | 187 | 7 / 9 |

The camera can only add simulated vehicles. Where the IZUM profile already puts more on an edge than the camera counted, the twin stays above the count; the counter itself is not checked against a hand count yet.

## Figures

![controllers_mean_waiting_time_s](figures/controllers_mean_waiting_time_s.png)

*Waiting time by controller and scenario. Source: SUMO digital twin izmir_twin_v1 (simulation), held-out seeds 1000–1009 (n = 10), 1 h after a 300 s warm-up; DQN/IPPO = mean of 3 training seeds. Error bars: 95 % CI.*

![controllers_mean_travel_time_s](figures/controllers_mean_travel_time_s.png)

*Travel time by controller and scenario. Source: SUMO digital twin izmir_twin_v1 (simulation), held-out seeds 1000–1009 (n = 10), 1 h after a 300 s warm-up; DQN/IPPO = mean of 3 training seeds. Error bars: 95 % CI.*

![controllers_co2_g_per_km](figures/controllers_co2_g_per_km.png)

*CO₂ by controller and scenario. Source: SUMO digital twin izmir_twin_v1 (simulation), held-out seeds 1000–1009 (n = 10), 1 h after a 300 s warm-up; DQN/IPPO = mean of 3 training seeds. Error bars: 95 % CI.*

![controllers_mean_stops](figures/controllers_mean_stops.png)

*Stops by controller and scenario. Source: SUMO digital twin izmir_twin_v1 (simulation), held-out seeds 1000–1009 (n = 10), 1 h after a 300 s warm-up; DQN/IPPO = mean of 3 training seeds. Error bars: 95 % CI.*

![peak_vs_fixed_time](figures/peak_vs_fixed_time.png)

*Morning peak: paired change against fixed-time on the same seeds. Source: SUMO digital twin izmir_twin_v1 (simulation), held-out seeds 1000–1009 (n = 10), 1 h after a 300 s warm-up; DQN/IPPO = mean of 3 training seeds. Error bars: 95 % CI.*

![ev_transit_with_without](figures/ev_transit_with_without.png)

*Emergency vehicle transit over the corridor route, scaled to 3 km, median of 10 EVs per run on held-out seeds 1000–1009, with and without the green wave, Webster base control. Source: SUMO digital twin izmir_twin_v1 (simulation), corridor_ai.reporting.greenwave_v1_0.*

![greenwave_variants](figures/greenwave_variants.png)

*Emergency green corridor: median EV transit saved by each variant kept on training seeds, on held-out seeds 1000–1009, 10 EVs per run, Webster base control. Source: SUMO digital twin izmir_twin_v1 (simulation).*

![learning_curves](figures/learning_curves.png)

*Training on the digital twin: return and waiting time per episode (moving mean), one line per training seed (0, 1, 2); DQN episodes simulate 30 min, IPPO episodes 1 h, so the two returns are not on one scale; episodes use randomised demand, so they are not the held-out evaluation. Source: ai/runs/*/izmir_twin_v1/*/episodes.csv (SUMO izmir_twin_v1, simulation).*

![safety_summary](figures/safety_summary.png)

*Safety rule violations counted by the phase machine (min green 10 s, max green 60 s, yellow 3 s, all-red 1 s, no conflicting greens) over every evaluation run, held-out seeds 1000–1009; DQN/IPPO cells cover all three training seeds. Source: SUMO digital twin izmir_twin_v1 (simulation).*

## Changes since v0.3

- **Network:** v0.3 ran on `osm_corridor_v1` (AI-side placeholder). v1.0 runs on the digital twin `izmir_twin_v1` built in `simulation/`: OSM network, IZUM-calibrated demand, ESHOT buses, an incident scenario, routes sorted by departure (an unsorted file had lost about 60 % of the demand). Absolute numbers are therefore not comparable with v0.3.
- **Policies:** DQN and IPPO retrained from scratch on the twin with the v0.3 settings (3 seeds each); every AI row is the mean over the three seeds.
- **Webster:** saturation flow swept (1500–1900 veh/h/lane) on training seeds per scenario instead of the fixed ASSUMPTION of 1800.
- **KPIs in proposal units:** minutes per 3 km, g/km CO₂, l/100 km fuel, stops, completed and unfinished trips, and a scorecard against the proposal targets.
- **Green wave:** v0.3's best was 38 % against fixed-time on `osm_corridor_v1` with all 11 lights. v1.0 measures against Webster on the twin, selects variants on training seeds and reports them on held-out seeds; the base, the network and the selection differ, so the two numbers are not a trend.
- **Not rerun:** the 15-min forecast (TASK-303) is still evaluated on the toy corridor only (gap G17).

## Limits

- The twin's demand is the IZUM counts scaled to what the network carries without gridlock (simulation/validation/REPORT.md): GEH < 5 is not reached against the full counts, so absolute travel times are not Izmir's.
- Signal plans are estimated with Webster, not the municipality's field plans.
- Policies were trained on the same twin (training seeds) and tested on unseen seeds; they were not tested on another network.
- Camera-calibrated scenarios cover only the two twin edges the Tekel camera sees; the rest of the demand is the IZUM profile (ADR 0008).
- Edge latency was measured on the development laptop; the Jetson/TensorRT target was not reachable.
