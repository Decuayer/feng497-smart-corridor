# Validation report: izmir_twin_v3

2026-12-24. Validation seeds 3100-3104, looked at once, after the configuration was fixed.
Data: `results_v3.json`. Every calibration attempt, including the failed ones:
[`calibration_v3_log.md`](calibration_v3_log.md).
Rebuild: `python -m corridor_twin --twin izmir_twin_v3 build`, then `... validate`.

## Verdict

**v3 does not validate better than v2, so v2 stays the official basis.** v3 is used only for what it
shows and v2 cannot: queues on the real feeder roads, in metres.

| | v2 (seeds 3000-3004) | v3 (seeds 3100-3104) |
|---|---|---|
| Morning counts, mean GEH (intervals below 5) | **6.6 (38 %)** | 7.2 (20 %) |
| Off-peak counts, mean GEH (intervals below 5) | 3.0 (88 %) | 3.0 (88 %) |
| Network speed am / pm (TomTom 23.4 / 17.3 km/h) | **21.3 / 17.6** | 29.4 / 30.1 |
| Vehicles still outside the map, pm_peak_100 | 1,593 | **171** |
| Queue length in metres | not visible | **per approach, below** |

The evening GEH is left out on purpose: 22.6 (v2) and 4.8 (v3) are measured against different targets.
v2 scaled the morning count by 1.14, v3 by 0.851. The v2 factor mixed normal and reversible lanes of the
profile artery. **So the evening demand of v2, and results v2.0 for the evening, rest on a factor that
is about a third too high**; read `pm_peak_100` of v2 as an overload scenario, not as a normal evening.

## Targets

| Target | Wanted | Measured | Status |
|---|---|---|---|
| Counts, am_peak_100 (observed counts) | GEH < 5 in >= 85 % of intervals | 20%, mean GEH 7.2 | **not met** |
| Counts, pm_peak_100 (counts scaled by the daily profile) | GEH < 5 in >= 85 % of intervals | 55%, mean GEH 4.8 | **not met** |
| Counts, offpeak (counts scaled by the daily profile) | GEH < 5 in >= 85 % of intervals | 88%, mean GEH 3.0 | met |
| Speed Marina Kavşağı -> Konak Pier at 08:15 | 26.0 km/h +-15 % | 36.3 km/h (+40 %) | **not met** |
| Speed Marina Kavşağı -> Konak Pier at 09:15 | 32.5 km/h +-15 % | 36.3 km/h (+12 %) | met |
| Speed Konak Pier -> Marina Kavşağı at 19:05 | 27.9 km/h +-15 % | 61.8 km/h (+122 %) | **not met** |
| Network speed, am_peak_100 (city-wide sanity range) | 17.3-23.4 km/h (this hour: 23.4) | 29.4 km/h | **not met** |
| Network speed, pm_peak_100 (city-wide sanity range) | 17.3-23.4 km/h (this hour: 17.3) | 30.1 km/h | **not met** |
| Teleports, am_peak_100 | <= 1 % of vehicles | 0.06% | met |
| Visible spillback, am_peak_100 | queues that fill the street behind a light | 9 streets | met |
| Deadlocks, am_peak_100 | none | 0 of 5 runs | met |
| Teleports, pm_peak_100 | <= 1 % of vehicles | 0.00% | met |
| Visible spillback, pm_peak_100 | queues that fill the street behind a light | 5 streets | met |
| Deadlocks, pm_peak_100 | none | 0 of 5 runs | met |
| Tekel camera flow on 1304275014, session 20261218T0900Z_midday | 320-488 veh/h | 350 veh/h (offpeak) | met |
| Tekel camera flow on 634192220, session 20261218T0900Z_midday | 283-531 veh/h | 7 veh/h (offpeak) | **not met** |

- **Counts.** The morning target is missed. The light at Çankaya behind Fevzi Paşa Blv. lets fewer
  vehicles pass than were counted there.
- **Network speed.** v3 is too fast in both peaks. The long feeder roads carry fast traffic and raise
  the mean, and the entry loads of uncounted streets are assumed. How much each contributes was not
  separated.
- **Sahil Blv. at 19:05** is as wrong as in v2 (+122 %).
- **Tekel, slip road:** the O/D programme sends almost nobody there. Not usable.

## Scenarios

| Scenario | Network km/h | Loaded | Still outside at the end | Teleports | Full streets behind lights | Runs with deadlock | Peak accumulation | Intervals above critical |
|---|---|---|---|---|---|---|---|---|
| `am_peak_100` | 29.4 | 18909 | 24 | 0.06% | 9 | 0/5 | 3393 | 55% |
| `pm_peak_100` | 30.1 | 16474 | 171 | 0.00% | 5 | 0/5 | 3039 | 32% |
| `pm_peak_110` | 26.1 | 17993 | 416 | 0.15% | 10 | 0/5 | 3452 | 59% |
| `pm_peak_120` | 22.4 | 19544 | 677 | 0.20% | 14 | 0/5 | 4434 | 66% |
| `pm_incident` | 30.2 | 16475 | 172 | 0.00% | 6 | 0/5 | 2978 | 31% |
| `pm_emergency` | 29.2 | 16476 | 201 | 0.03% | 5 | 0/5 | 2848 | 36% |
| `event_kordon` | 23.2 | 17419 | 275 | 0.06% | 14 | 0/5 | 4106 | 62% |
| `offpeak` | 35.4 | 15374 | 71 | 0.00% | 1 | 0/5 | 2282 | 6% |

## Queue length per approach (km)

Mean of the longest queue over five seeds, smallest and largest seed in brackets.

| Approach | Length (km) | `am_peak_100` | `pm_peak_100` | `pm_peak_110` | `offpeak` |
|---|---|---|---|---|---|
| Altınyol → Talatpaşa Blv. | 4.0 | 0.89 (0.45–2.00) | 0.82 (0.03–1.71) | 0.94 (0.32–2.00) | 0.37 (0.03–1.71) |
| Ankara Cd. → Talatpaşa Blv. | 3.6 | 0.69 (0.31–1.55) | 0.64 (0.03–1.26) | 0.76 (0.32–1.55) | 0.28 (0.03–1.26) |
| Şehitler Cd. → Talatpaşa Blv. | 3.4 | 0.30 (0.03–0.57) | 0.15 (0.03–0.32) | 0.40 (0.03–0.66) | 0.03 (0.03–0.03) |
| Mustafa Kemal Sahil Blv. → Fevzi Paşa Blv. | 4.4 | 0.62 (0.16–1.20) | 0.66 (0.40–1.04) | 1.10 (0.75–1.40) | 0.00 (0.00–0.00) |
| Mithatpaşa Cd. → Konak | 1.7 | 0.35 (0.00–0.59) | 0.00 (0.00–0.00) | 0.12 (0.00–0.59) | 0.00 (0.00–0.00) |
| İnönü Cd. → Konak | 2.2 | 0.14 (0.07–0.46) | 0.00 (0.00–0.00) | 0.30 (0.00–1.38) | 0.00 (0.00–0.00) |
| Eşrefpaşa Cd. | 1.4 | 0.18 (0.15–0.23) | 0.09 (0.00–0.15) | 0.32 (0.15–0.54) | 0.00 (0.00–0.00) |
| Yeşildere Cd. | 4.1 | 0.02 (0.02–0.02) | 0.02 (0.02–0.02) | 0.02 (0.02–0.02) | 0.02 (0.02–0.02) |
| Gaziler Cd. | 2.2 | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) | 0.00 (0.00–0.00) |

Altınyol, Ankara Cd. and Şehitler Cd. share their last streets before Talatpaşa Blv., so their queues
overlap and must not be added up. The queues differ a lot between seeds (Altınyol in the evening: 0.03 to 1.71 km). Quote the range, not
only the mean. No queue length was ever measured in the field here, so these are results of the model.

![Speed on the longest queues, evening](figures/v3_speedmap_pm_peak_100.png)

## Limits

- Behaviour was chosen for its fit to the counts and was the worst of four finalists by total score.
- `design_entry_load` was introduced after a bad look at seeds 3000-3004 and then chosen on 2000-2002.
- Entry loads, kerb stops, bus bay and signal plans are ASSUMPTION. Simulation only.
