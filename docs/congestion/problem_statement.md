# Congestion in the Alsancak–Konak corridor: problem statement

Opening document of the congestion study. 2026-12-19. Simulation study only: nothing in it
commands a real signal, and no simulated number is a field result.

## 1. Study area

Pilot bounding box 38.4150–38.4410 N, 27.1250–27.1550 E: the arterial network between Alsancak
Station and Konak Pier, with the Talatpaşa, Şair Eşref, Gazi, Fevzi Paşa and Cumhuriyet
boulevards, and the links to Altınyol, Yeşildere and the Konak tunnel at its edges. Six pilot
intersections: Alsancak Station, Lozan, Montrö, Basmane, Çankaya and Konak Pier.

## 2. Peak periods

| Period | Modelled hour | Evidence |
|---|---|---|
| Morning peak | 07:30–08:30 | Counted at two points inside the area |
| Evening peak | 17:00–18:00 | **Not counted inside the area.** Derived from the morning counts × 1.14 (Anadolu Cd. profile, ASSUMPTION). **Wrong, found on 2026-12-24: the daily totals give 0.85**, see gap G29 |

City-wide data say the evening is the worse of the two, so it is the study's hardest regular case.

## 3. Symptoms to reproduce and to treat

- Stop-and-go waves on the arterials and standstill at the worst junctions.
- Spillback: a queue that reaches the junction behind it and blocks it ("blocked box").
- Side streets that do not get a turn while the main road is saturated.
- Buses held in the same queues as cars.
- Ambulances and fire trucks that cannot reach the stop line, so a green light alone does not help.

## 4. Evidence

| Source | Value | Scope |
|---|---|---|
| IZUM counts, weekday medians since 2024 | Fevzipaşa direction 3,463 veh/h (702 days); Alsancak direction 1,872 veh/h (562 days) | 07:30–08:30; the mapping of both points to street edges is an ASSUMPTION |
| IZBB travel times, Marina Kavşağı ↔ Konak Pier, weekday medians | 26.0 km/h at 08:15; 32.5 km/h at 09:15; 27.9 km/h at 19:05 | 6.5 km segment; only its Konak end is in the twin |
| [TomTom Traffic Index 2025, Izmir](https://www.tomtom.com/traffic-index/izmir-traffic/) | Morning rush 23.4 km/h, congestion 68.5 %; evening rush 17.3 km/h, congestion 118.6 %; rush-hour mean 19.9 km/h | City-wide: a sanity range, not a target for single streets. Values as given in the study brief |
| Tekel camera, recorded session 2026-12-18 12:00 | 119 vehicles in 9 min by hand: Talatpaşa 500 veh/h, Ziya Gökalp slip road 293 veh/h | Midday, one camera; the automatic count finds 71 % of them ([accuracy](../../edge/reports/flows/README.md)) |

## 5. Why the previous results do not answer the question

The first twin (`izmir_twin_v1`) runs at 25 % of the observed peak counts, because it locks up at
100 %. Its traffic flows freely, so controller results on it say little about a jammed Alsancak.

Diagnosis at 100 % of the counts (AM, seed 1000, 75 simulated minutes):

| Load on the uncounted entries | Vehicles loaded | Entered | Never entered | Teleports |
|---|---|---|---|---|
| 0.15 | 11,748 | 8,250 | 3,498 | 1,025 |
| 0.5 | 25,141 | 14,872 | 10,269 | 1,367 |
| 1.0 | 43,675 | 17,288 | 26,387 | 2,007 |

This is not Izmir's congestion. It includes modelling faults, for example:

- **Merges with strict priority.** In an isolated test of a saturated 2 + 2 → 3 lane merge, the side
  road gets 39 veh/h against 3,597 on the main road. With alternating (zipper) merging both get
  2,652 veh/h.
- **Missing signals**, e.g. Fevzi Paşa Blv. × Gazi Osman Paşa Blv. (4 + 2 lanes) has none.

These are corrected first, and documented one by one, before any strategy is compared.

## 6. What the study will answer

1. Which control strategies and operational measures reduce delay, spillback and emissions in the
   congested twin, by how much, and with what uncertainty.
2. Which combination is the most robust to more demand, an incident, sensor failure and loss of the
   central link.
3. How much of the congestion signals can treat, and how much is missing capacity that they cannot.
4. What a field trial must measure before anybody relies on these numbers.

## 7. What it will not answer

- The benefit on the real streets. That needs the field trial.
- Effects outside the area, changes of route or travel mode, and induced traffic.
- Pedestrians and the tram, which are not modelled.
- The investment case: CAPEX/OPEX is Ayça's analysis. The electronics' fail-safe time is Tolga's.

## 8. Data missing from the municipality

- Field signal plans, offsets and controller types.
- Turning-movement counts, and evening counts inside the area.
- Detector data, and the exact positions of the IZUM count stations.
- Bus-stop positions with dwell times; legal and illegal kerbside parking.
- Incident logs.
- Lane markings and turn lanes at the six squares.
