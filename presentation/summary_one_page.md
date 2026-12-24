# Izmir Smart Corridor: one-page summary

FENG 497 capstone, Izmir University of Economics. All results are from a **computer simulation** (SUMO
digital twin). Nothing was tested on a real traffic light.

## Question

In the peaks, more cars want to enter Alsancak–Konak than its streets can serve. What can traffic signals do
about it, what can they not do, and what should the municipality try first?

## Approach

- **Digital twin** `izmir_twin_v2`: OpenStreetMap streets, 38 lights, 100 % of the peak demand (morning:
  counted; evening: morning counts × 1.14). **The evening factor was wrong:** the daily totals of the same data
  set give 0.85. Read "evening peak" below as an overload, about a third above a normal evening.
  The twin is not a perfect copy: GEH < 5 in 38 % of the morning intervals (target 85 %).
- **Options on the same traffic:** today's plans (assumed), re-timed plans, vehicle actuation, max-pressure,
  three learned controllers, a spillback guard, gating, and street measures.
- **Method:** tuned on 3 seeds, plan registered, then 1,872 runs on 12 test seeds. Paired comparison with
  today's plans **and** with better fixed plans, corrected for the number of comparisons.
- **Safety layer** above every controller: green 10–60 s, yellow 3 s, all-red 1 s, never conflicting greens.
- **Camera counts** (Tekel) may set simulated demand. They never choose a signal phase. The live count finds
  46 % of the vehicles of a hand count, the offline count 71 %.

## Results

Change of the total delay against today's assumed plans, 12 seeds, ± 95 % interval:

| | Evening overload | Morning peak |
|---|---|---|
| B1, re-timed fixed plans | −18.4 % ± 1.9 | −8.6 % ± 2.8 |
| **S1, max-pressure** | **−23.9 % ± 3.5** | **−9.6 % ± 4.0** |
| B1 + bus bays and one turn ban | −27.1 % ± 2.3 | −25.4 % ± 3.3 |
| S1 + bus bays and one turn ban | −32.4 % ± 4.2 | −31.3 % ± 2.7 |
| Best learned controller (S3) | −5.3 % ± 5.1, not clear | +19.7 % ± 7.8 |

- **S1 against B1:** −6.7 % in the evening; no clear difference in the morning.
- **The price of S1:** the worst side streets wait 567 s instead of 334 s, and delay at Basmane rises from 57 s to
  131 s. With 10 % of the detectors dead, the gain is no longer clear.
- **Ambulance:** the green wave cuts the trip from 583 s to 318 s (−45 %). The target was −50 %; these streets
  allow at most −52 %.
- **Against the proposal:** safety violations met (0 in 1,872 runs). Travel time, CO₂ and ambulance are better but
  below target. Waiting time at the six pilots is not met: it rises by 19 % under S1.

## Recommendation

1. Re-time the fixed plans for the peaks (B1).
2. Decide on bus bays and on banning left turns from Gazi Osman Paşa Blv. at Çankaya.
3. Test S1 in shadow mode, then in a supervised pilot with rollback rules. A city that does not accept longer
   waits in side streets should stay with B1.

Details: [recommendation](../docs/congestion/RECOMMENDATION.md), [results v2.0](../ai/reports/results_v2.0/REPORT.md).

## Limits

- Today's signal plans are assumed, and no evening count exists inside the area.
- Drivers do not react to better or worse streets; pedestrians and the tram are not modelled.
- Fail-safe response (Tolga) and queueing, costs (Ayça) are pending.
