# Validation report: izmir_twin_v1

2026-12-18 (rebuilt the same day after a route-file ordering fix, see below). Seeds 1000, 1001,
1002. Each run is 15 min of warm-up plus 1 h of measurement, with counts compared per 15-min
interval. Data: `results.json`; scans in `../network/izmir_twin_v1/generated/*_scan.json`.
Rebuild: `python -m corridor_twin build && python -m corridor_twin validate`.

## Summary

| Target | Result | Status |
|---|---|---|
| Flows: GEH < 5 for ≥ 85 % of the observed count points and intervals | AM peak, the only hour with observed counts: **0 %** of 24 point-intervals. The runnable scenarios carry only 25 % of the observed counts (see capacity). | **not met** |
| Travel times (IZBB segment speeds, MAPE) | Marina Kavşağı ↔ Konak Pier: APE 45 % (08:15), 16 % (09:15), 103 % (19:05); MAPE **55 %** | **not met** |
| No gridlock or excessive teleports | all five scenarios gridlock-free on 3 seeds (≤ 1.0 % never inserted, ≤ 8 teleports) | **met** |

**In plain words:** the twin's road layout, signals and routes are fit for testing controllers.
Its traffic volume is not yet Izmir's. Without gridlock it carries only about **25 % of the
observed morning-peak counts** at the two IZUM points. Morning speeds on the Konak approach are
now close to the observed ones (16–45 % too fast); the evening is still twice too fast. Every
result on this twin is therefore a result for a **lighter-than-real demand**, and the reports
say so.

### Correction made on 2026-12-18 (route-file ordering)

The first build of the day wrote route files whose flows were **not sorted by begin time**
(observed-point flows, then the remaining-entry flows, then the ESHOT buses). SUMO reads route
files incrementally and expects that order: elements further down started late or were dropped
without a warning. The effect was large: only ~40 % of the sampled demand entered the network,
the bus lines started in the last ~20 min, and the incident blocker never appeared (the incident
scenario was identical to the AM peak). The build now sorts every route file by departure
(`scenarios.sort_by_depart`, unit test in `tests/test_demand.py`); both capacity scans, the
scale knobs, the Webster plans and this validation were redone. Earlier numbers of the day
(e.g. "30 % of the counts", "MAPE 86 %") are superseded.

## What is compared

- **Counts (IZUM open data, weekdays since 2024-01-01).**
  - Two points inside the network: Cumhuriyet Blv. "Fevzipaşa" direction, mapped to Fevzi Paşa
    Blv. eastbound (edge `649742760#0`), and Cumhuriyet Blv. "Alsancak" direction (`1557925054#2`).
    Both mappings are ASSUMPTIONs (`build_config.yaml`).
  - Only the AM window (07:00–09:00) is observed at these points: medians 3,463 and 1,872 veh/h,
    over 702 and 562 days.
  - The PM and evening targets are the AM values × the Anadolu Cd. hour profile (PM 1.14,
    evening 0.43). They are labelled "profile-scaled" in the figures and are not observations.
- **Travel times (`izbb-hiz-sure-verileri.xlsx`).**
  - Weekday median speeds on Marina Kavşağı → Konak Pier at 08:15 and 09:15, and the reverse at
    19:05.
  - Only the Konak end of this 6.5 km segment lies inside the twin. The model speed is measured
    on the part inside (16 and 10 edges), so the comparison is indicative only.

## Results

### Counts

| Scenario (runnable) | Hour | Points < GEH 5 | Max GEH | Model veh/h (Fevzipaşa / Alsancak), mean of 3 seeds | Target veh/h (full counts) |
|---|---|---|---|---|---|
| base | 19:00–20:00 (profile-scaled) | 0 / 24 | 26.8 | 711 / 396 | 1,486 / 803 |
| am_peak | 07:30–08:30 (observed) | 0 / 24 | 59.5 | 829 / 431 | 3,463 / 1,872 |
| pm_peak | 17:00–18:00 (profile-scaled) | 0 / 24 | 63.9 | 917 / 513 | 3,941 / 2,130 |

The runnable scenarios carry these shares of the counts **on purpose** (`observed_scale`: am
0.25, pm 0.25, off-peak 0.5), so they cannot meet a GEH target against the full counts. Against
the scaled targets they are close (AM Fevzipaşa: 829 against 0.25 × 3,463 = 866 veh/h). At the
full counts the twin gridlocks: in the AM peak 26 % of the vehicles are never inserted and 920
teleport (scan, seed 1000).

![GEH, runnable scenarios](figures/geh_scatter.png)

### Travel times

| Segment (part inside the twin) | Snapshot | Observed km/h (days) | Model km/h | APE |
|---|---|---|---|---|
| Marina Kavşağı → Konak Pier | 08:15 | 26.0 (689) | 37.7 | 45 % |
| Marina Kavşağı → Konak Pier | 09:15 | 32.5 (684) | 37.7 | 16 % |
| Konak Pier → Marina Kavşağı | 19:05 | 27.9 (687) | 56.7 | 103 % |

### Network capacity (why the demand is scaled)

![Capacity scans](figures/capacity_scan.png)

- **Right:** share of the observed counts, entries at the configured load. AM and PM stay under
  the 2 % limit only up to 0.25 (AM only with the entry load lowered to 0.15); the evening hour
  up to 0.75.
- **Left:** AM entry load with the observed share at 0.25: gridlock-free up to 0.15 (chosen).
- A diagnostic run (AM, entries ×0.5) put the largest delays at **unsignalised priority
  junctions**:
  - trunk-link merges into Yeşildere Cd. and Gazi Blv.;
  - the Konak tunnel exit;
  - Mithatpaşa Cd. at the Konak junction;
  - lane drops (3 → 2) on trunk links.

  In Izmir several of these are signalised or grade-separated, or have more lanes than OSM
  shows.

## Method notes

- **Gridlock criterion:** teleports ≤ 1 % of inserted vehicles, and vehicles never inserted ≤ 2 %
  of loaded ones (`calibrate.gridlock_free`).
- **Training headroom:** the AI trains on `base` with demand ×0.8–1.3. Base uses 0.5 of the
  evening counts (gridlock-free up to 0.75) and 0.38 of the entry load. The ×1.5 evaluation
  scenario is a deliberate stress test beyond that range.
- **Signals:** Webster plans from the AM design demand of the runnable scenario. ASSUMPTION:
  estimated, not field plans.

## What would close the gap (ordered)

1. **Junction capacity at the bottlenecks above.** Check OSM lanes and signals against
   satellite images, model missing signals, and use zipper or priority fixes at the merges.
   Then raise `observed_scale` by re-running both scans.
2. **Speed realism.** Calibrate the vehicle type (speedFactor, tau, accel) and the junction
   speeds; model the bus stops on Cumhuriyet and Gazi Blv.
3. **More counts.** The Tekel camera flows (Phase 4, ADR 0008), more cameras with ROI, and
   IZUM PM/evening data at the two points (the files have them for other arteries only).
4. A longer travel-time segment inside the network (probe data).
