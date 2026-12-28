# Izmir Smart Corridor: one-page summary

FENG 497 capstone, Izmir University of Economics. All results are from a **computer simulation** (SUMO
digital twin). Nothing was tested on a real traffic light.

## Question

In the peaks, more cars want to enter Alsancak–Konak than its streets can serve. What can traffic signals do
about it, what can they not do, and what should the municipality try first?

## Approach

- **Digital twin** `izmir_twin_v2`: OpenStreetMap streets, 38 lights, 100 % of the peak demand (morning:
  counted; evening: morning counts × 0.85). An earlier evaluation (v2.0) used 1.14 for the evening by mistake; it
  is kept as an overload scenario, about a third above a normal evening.
  The twin is not a perfect copy: GEH < 5 in 38 % of the morning intervals (target 85 %).
- **Options on the same traffic:** today's plans (assumed), re-timed plans, vehicle actuation, max-pressure,
  three learned controllers, a spillback guard, gating, and street measures.
- **Method:** tuned on 3 seeds, plan registered, then 972 runs on 12 test seeds (v3.0; 1,872 runs in v2.0). Paired comparison with
  today's plans **and** with better fixed plans, corrected for the number of comparisons.
- **Safety layer** above every controller: green 10–60 s, yellow 3 s, all-red 1 s, never conflicting greens.
- **Camera counts** (Tekel) may set simulated demand. They never choose a signal phase. Six
  cameras were counted from recordings. Against hand counts at Tekel, the offline count finds 71 % of the vehicles at midday and 92 %
  in the morning peak, where its total is 15 % too high; the live model finds 46 %.

## Results

Change of the total delay against today's assumed plans, 12 seeds, ± 95 % interval (results v3.0):

| | Morning peak | Evening peak | Evening overload |
|---|---|---|---|
| B1, re-timed fixed plans | −9.6 % ± 4.0 | −4.4 % ± 3.5, not clear | −19.0 % ± 2.5 |
| S1, max-pressure | −12.7 % ± 5.0 | −6.2 % ± 2.6 | **−27.7 % ± 3.2** |
| S1-fair | +3.4 % ± 6.1, not clear | +1.4 % ± 2.6, not clear | −17.1 % ± 3.3 |
| **S3-select, learned choice of lights** | **−17.6 % ± 4.0** | **−8.0 % ± 2.9** | −22.1 % ± 4.4 |

- **S3-select** learns which lights follow the queues and which keep a fixed plan. In the morning it clearly beats B1 and
  S1; in the evening those differences are not clear. Learning that controls the lights directly lost to B1 (v2.0).
- **The price of S1:** the slowest side streets wait 484 s instead of 309 s in the morning and 361 s instead of 176 s in
  the evening. S3-select shows no such rise (204 s and 154 s).
- **Weak points:** with 10 % of the detectors dead, the gain of S1 is no longer clear; S3-select was not tested with
  faults. Its three trainings share only 8 of 38 lights.
- **Street works (v2.0):** with bus bays and one turn ban, B1 reaches −27.1 % and −25.4 % (evening overload, morning).
- **Ambulance:** the green wave cuts the trip from 569 s to 315 s in the morning (−45 %) and by 44 % in the evening. The
  target was −50 %; an empty road would give about 51 %.
- **Two more areas** with assumed traffic: around Yeşilyurt and Köstence the method works (−51 % with S1 in the morning),
  south-west of Konak it makes things worse (+80 %).
- **Against the proposal:** safety violations met (0 in 2,844 runs). Travel time, CO₂ and ambulance are better but
  below target. Waiting time at the six pilots is not met: it rises by 19 % under S1 in the overload.

## Recommendation

1. Re-time the fixed plans for the peaks (B1). Not for the whole day: off-peak they are 9 % worse than today.
2. Decide on bus bays and on banning left turns from Gazi Osman Paşa Blv. at Çankaya.
3. Test S3-select and S1 in shadow mode and with failing detectors, then the better one in a supervised pilot with
   rollback rules. S1 alone makes side streets wait longer.

Details: [recommendation](../docs/congestion/RECOMMENDATION.md), [results v3.0](../ai/reports/results_v3.0/REPORT.md), [results v2.0](../ai/reports/results_v2.0/REPORT.md).

## Limits

- Today's signal plans are assumed, and no evening count exists inside the area.
- Drivers do not react to better or worse streets; pedestrians and the tram are not modelled.
- Fail-safe response (Tolga) and queueing, costs (Ayça) are pending.
