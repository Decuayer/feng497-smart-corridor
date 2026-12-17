# Validation report: izmir_twin_v1

2026-12-18. Seeds 1000, 1001, 1002. Each run is 15 min of warm-up plus 1 h of measurement, with
counts compared per 15-min interval. Data: `results.json` (runnable scenarios) and
`results_full_observed_demand.json` (the same build with `observed_scale` 1.0 for every hour).
Rebuild: `python -m corridor_twin build && python -m corridor_twin validate [--tag ...]`.

## Summary

| Target | Result | Status |
|---|---|---|
| Flows: GEH < 5 for ≥ 85 % of the observed count points and intervals | AM peak, the only hour with observed counts: **0 %** of 24 point-intervals (runnable scenario and full demand). Evening hour against profile-derived targets: 54 % at full demand. | **not met** |
| Travel times (IZBB segment speeds, MAPE) | Marina Kavşağı ↔ Konak Pier: model 43–61 km/h against observed 26–33 km/h; MAPE **86 %** (runnable), **73 %** (full demand) | **not met** |
| No gridlock or excessive teleports at base demand | base: 0 teleports, 0 vehicles left uninserted (3 seeds), also at demand ×1.3 | **met** |

**In plain words:** the twin's road layout, signals and routes are fit for testing controllers.
Its traffic volume is not yet Izmir's. Without gridlock it carries only about **30 % of the
observed morning-peak counts** at the two IZUM points. It also runs too fast: the simulated
vehicles have no delays from the junctions, parking and bus stops that slow real traffic. Every
result on this twin is therefore a result for a **lighter-than-real demand**, and the reports
say so.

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

| Scenario (runnable) | Hour | Points < GEH 5 | Max GEH | Model veh/h (Fevzipaşa / Alsancak) | Target veh/h |
|---|---|---|---|---|---|
| base | 19:00–20:00 (profile-scaled) | 0 / 24 | 17.5 | 939 / 493 | 1,486 / 803 |
| am_peak | 07:30–08:30 (observed) | 0 / 24 | 53.8 | 1,000 / 524 | 3,463 / 1,872 |
| pm_peak | 17:00–18:00 (profile-scaled) | 0 / 24 | 57.6 | 1,122 / 605 | 3,941 / 2,130 |

The runnable scenarios carry these shares of the counts **on purpose** (`observed_scale`: am 0.3,
pm 0.3, off-peak 0.65), so they cannot meet a GEH target against the full counts. The table
shows how far they are from Izmir.

| Full observed demand (`observed_scale` 1.0) | Points < GEH 5 | Max GEH | Model veh/h | Vehicles never inserted | Teleports |
|---|---|---|---|---|---|
| base (profile-scaled) | 13 / 24 (54 %) | 9.7 | 1,237 / 734 | 4.6 % | 0–4 |
| am_peak (observed) | 0 / 24 | 57.2 | 1,342 / 1,426 | 29 % | 377–434 |
| pm_peak (profile-scaled) | 0 / 24 | 59.4 | 1,453 / 1,476 | 35 % | 435–453 |

![GEH, runnable scenarios](figures/geh_scatter.png)
![GEH, full observed demand](figures/geh_scatter_full_observed_demand.png)

### Travel times

| Segment (part inside the twin) | Snapshot | Observed km/h (days) | Model km/h, runnable / full demand | APE runnable / full |
|---|---|---|---|---|
| Marina Kavşağı → Konak Pier | 08:15 | 26.0 (689) | 49.0 / 43.5 | 89 % / 67 % |
| Marina Kavşağı → Konak Pier | 09:15 | 32.5 (684) | 49.0 / 43.5 | 51 % / 34 % |
| Konak Pier → Marina Kavşağı | 19:05 | 27.9 (687) | 61.0 / 61.0 | 119 % / 119 % |

### Network capacity (why the demand is scaled)

![Capacity scans](figures/capacity_scan.png)

- **Left:** the first calibration matched the assumed entry rates and the IZUM points in one
  routeSampler run. At the full entry load the twin jams in every hour: 20–60 % of the vehicles
  are never inserted.
- **Right:** the final method matches the observed points first, then fills the remaining
  entries (two-stage sampling). It stays gridlock-free up to 0.85 of the evening counts but only
  0.3 of the AM and PM counts.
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
- **Training headroom:** the AI trains on `base` with demand ×0.8–1.3. Base uses 0.65 of the
  evening counts and 0.38 of the entry load, so ×1.3 (0.85) stays inside the tested range. It is
  checked: 0 teleports and 4 of 3,516 vehicles never inserted at ×1.3, seed 1000.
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
