# Validation report: izmir_twin_v2

2026-12-19. Validation seeds 3000–3004, which the calibration never used. 30 min warm-up, 60 min peak,
30 min cool-down, teleport after 600 s. Data: `results_v2.json`, `calibration_v2_confirm.json`.
Rebuild: `python -m corridor_twin --twin izmir_twin_v2 build`, then `... validate`.

## In plain words

v1 carried 25 % of the observed peak counts, because it gridlocked above that. v2 **asks for 100 %**
of them and stays alive: no deadlock in 40 runs, at most 0.74 % teleports. It is congested the way a
city centre is: peak speeds of 17.6 and 21.3 km/h, full streets behind 11–15 lights, vehicles waiting
to get in, and an overload that lowers the network's own output.

**It is not a perfect copy.** The streets serve about 87–89 % of the two morning counts, so the GEH
target is not met, and one of three observed speeds is far off.

## Targets

| Target | Wanted | Measured | Status |
|---|---|---|---|
| Counts, am_peak_100 (observed counts) | GEH < 5 in >= 85 % of intervals | 38%, mean GEH 6.6 | **not met** |
| Counts, pm_peak_100 (counts scaled by the daily profile) | GEH < 5 in >= 85 % of intervals | 0%, mean GEH 22.6 | **not met** |
| Counts, offpeak (counts scaled by the daily profile) | GEH < 5 in >= 85 % of intervals | 88%, mean GEH 3.0 | met |
| Speed Marina Kavşağı -> Konak Pier at 08:15 | 26.0 km/h +-15 % | 32.0 km/h (+23 %) | **not met** |
| Speed Marina Kavşağı -> Konak Pier at 09:15 | 32.5 km/h +-15 % | 32.0 km/h (-2 %) | met |
| Speed Konak Pier -> Marina Kavşağı at 19:05 | 27.9 km/h +-15 % | 59.3 km/h (+113 %) | **not met** |
| Network speed, am_peak_100 (city-wide sanity range) | 17.3-23.4 km/h (this hour: 23.4) | 21.3 km/h | met |
| Network speed, pm_peak_100 (city-wide sanity range) | 17.3-23.4 km/h (this hour: 17.3) | 17.6 km/h | met |
| Teleports, am_peak_100 | <= 1 % of vehicles | 0.04% | met |
| Visible spillback, am_peak_100 | queues that fill the street behind a light | 11 streets | met |
| Deadlocks, am_peak_100 | none | 0 of 5 runs | met |
| Teleports, pm_peak_100 | <= 1 % of vehicles | 0.60% | met |
| Visible spillback, pm_peak_100 | queues that fill the street behind a light | 15 streets | met |
| Deadlocks, pm_peak_100 | none | 0 of 5 runs | met |
| Tekel camera flow on 1304275014, session 20261218T0900Z_midday | 320-488 veh/h | 1131 veh/h (offpeak) | **not met** |
| Tekel camera flow on 634192220, session 20261218T0900Z_midday | 283-531 veh/h | 6 veh/h (offpeak) | **not met** |

### Why the open targets are open

- **AM counts (38 % of intervals, mean GEH 6.6).** All counted vehicles are requested; the queues at
  Basmane and Çankaya keep some of them waiting. The real field plans are unknown. Ours are
  estimated (B0), and better plans may well serve the counts.
- **PM counts.** There is no observed PM count. The target is the AM count times the daily profile
  (×1.14), so it is *demand*, and an overloaded hour serves less than its demand. Read this row as the
  size of the overload, not as a comparison with a measurement.
- **08:15 speed (+23 %).** 08:15 and 09:15 (26.0 and 32.5 km/h) fall in the same modelled hour, so one
  value cannot meet both. The twin gives 32.0 km/h.
- **19:05 speed, Konak → Marina (+113 %).** The network has no signal and no count on this stretch; the
  real queue probably comes from beyond the study area. Nothing here can calibrate it. **Do not use
  the twin for this direction of the Sahil Blv.**
- **Tekel camera.** The two rows compare a midday recording with the 19:00 off-peak hour. The proper
  comparison is the camera scenario below.

## Scenarios

| Scenario | Network km/h | Loaded | Still outside at the end | Teleports | Full streets behind lights | Runs with deadlock | Peak accumulation | Intervals above critical |
|---|---|---|---|---|---|---|---|---|
| `am_peak_100` | 21.3 | 23142 | 366 | 0.04% | 11 | 0/5 | 2693 | 38% |
| `pm_peak_100` | 17.6 | 24802 | 1593 | 0.60% | 15 | 0/5 | 3371 | 57% |
| `pm_peak_110` | 15.2 | 27151 | 2698 | 0.68% | 16 | 0/5 | 3641 | 65% |
| `pm_peak_120` | 13.4 | 29574 | 4017 | 0.74% | 15 | 0/5 | 3959 | 71% |
| `pm_incident` | 17.8 | 24796 | 1597 | 0.62% | 16 | 0/5 | 3446 | 57% |
| `pm_emergency` | 17.3 | 24805 | 1645 | 0.51% | 14 | 0/5 | 3458 | 56% |
| `event_kordon` | 16.1 | 25839 | 2100 | 0.61% | 20 | 0/5 | 3900 | 62% |
| `offpeak` | 23.9 | 18870 | 540 | 0.04% | 3 | 0/5 | 1743 | 0% |

"Above critical" counts 5-min intervals with more vehicles than the critical accumulation.

**The incident barely shows.** The car blocks a lane of Cumhuriyet Blv. from minute 40 to 60 (checked in
the stop output), but in a saturated hour the stop line, not the lost mid-block lane, limits the
street. Network totals stay within the spread of the seeds.

## Network MFD

![MFD per scenario](figures/v2_mfd.png)

Production rises to about 49,700 veh-km/h at **2,150 vehicles** (critical accumulation, bins of 100
vehicles) and falls to 34,000–38,000 above 3,000 vehicles: about a quarter of the capacity is lost to
overload. The off-peak stays below the critical value, the AM peak is above it 38 % of the time and the
PM peak 57 %. Source: `pm_peak_100` at 40–120 % demand, seeds 2000–2002.

## Counts

![Served flow and counts](figures/v2_geh_scatter.png)

## Camera scenario

`camera_calibrated_20261218_midday`, seeds 3000–3002. v1 could only add vehicles. Now a camera count is a
target and a ceiling in the O/D programme, so it also removes traffic.

| Street | Planned without the camera | Counted (5-min range) | Planned with it | In the simulation | By hand (9 min) |
|---|---|---|---|---|---|
| Talatpaşa Blv. | 1,436 veh/h | 404 (320–488) | 404 | 408 | 500 |
| Ziya Gökalp slip road | 219 veh/h | 407 (283–531) | 219 | 192 | 293 |

GEH < 5 in **29 %** of 72 five-minute bins: target of 85 % **not met**.

Rebuilt on 2026-12-20 with the better offline count. The first version reported 74 %, but from counts that
missed about half of the vehicles ([`edge/reports/flows/`](../../edge/reports/flows/)): a good fit to a wrong
number. Open points:

- The slip road: the O/D programme does not go above its 219 veh/h from the city counts, the camera says
  407, the hand count 293. The sources disagree, and the camera counts waiting cars twice there.
- Talatpaşa: the mean fits the camera within 1 %, but the camera is still about 19 % below the hand count.
- Five-minute counts of 25–45 vehicles also scatter by chance.

The peak scenarios do not use the camera, so the strategy comparison is not affected.

## Calibration

1. Latin hypercube, 40 samples over 11 parameters in published ranges, AM, PM and off-peak, seed 2000.
   It exposed two more network defects (F15, F16). After fixing them it was repeated.
2. 20 samples in the best part of the ranges, seeds 2000–2002.
3. The three best driver sets with two PM loads, seeds 2000–2002 (`calibration_v2_confirm.json`).

Chosen: `tau` 1.08 s, `minGap` 2.1 m, `sigma` 0.25, `speedDev` 0.06, `impatience` 0.47,
`jmTimegapMinor` 1.36 s, `lcStrategic` 2.32, 1 % of drivers reroute; entry loads 0.52 (AM), 0.57 (PM),
0.40 (off-peak). The PM load of 0.65 scored 8.21 against 8.31, less than the spread between seeds; 0.57 was
taken because its network speed (17.5 km/h) is nearest to TomTom's 17.3 km/h.

**Corrections.** (a) Stages 1 and 2 scored the 19:05 speed on the wrong direction of the Sahil Blv. The
term was removed and stage 3 repeated without it; the same driver set won. (b) The raw files of stages
1 and 2 were lost in a rebuild. Their configuration is in `sweep.py` and they are deterministic; only
stage 3 is committed as evidence.

## Limits

- No parking friction: the OSM extract has no kerbside-parking tags on these arteries.
- Bus stops use OSM positions; stopping in the lane and the 20 s dwell are ASSUMPTION.
- Entry loads of uncounted streets are calibrated, not measured. Two counts anchor the whole network.
- TomTom speeds are city-wide. They are a sanity range, not a target.
- Signal plans are estimated. Simulation only.
