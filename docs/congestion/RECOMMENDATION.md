# Less congestion in Alsancak–Konak: recommendation to the municipality

Status: **draft, numbers pending the registered final evaluation.** Simulation study of the Izmir Smart
Corridor project (FENG 497). Nothing here is a field result, and nothing in the project commands a real
traffic light. Turkish version: [`presentation/recommendation_tr.md`](../../presentation/recommendation_tr.md).

## 1. Executive summary

PENDING: written after the final evaluation.

## 2. Diagnosis

**What happens in the peaks.** The twin asks for 100 % of the counted morning traffic and 1.14 times that in
the evening. The streets cannot serve all of it. Above about 2,150 vehicles in the network, every further
vehicle lowers the number that get through. Under plans like today's, the evening peak stays above that
point for about an hour.

**Where it is worst.** Of the six pilot intersections, Basmane and Çankaya have the longest delays, followed
by Alsancak Station. Lozan and Montrö still flow. Streets stand full behind 11 to 15 lights in the peaks.

| Cause | What the simulation shows | Can signals treat it? |
|---|---|---|
| Too much traffic for the streets | Vehicles wait outside the area in both peaks | **No.** Signals only decide who waits and where |
| Blocked junctions (spillback) | Green time is lost because the street ahead is full | Partly: better timing about halves it |
| Signal timing | Re-timing fixed plans alone already lowers the delay | Yes |
| Conflicting movements | Without left turns from Gazi Osman Paşa Blv. at Çankaya the delay falls in both peaks; none of three other bans helped in both | Partly |
| Buses stopping in the lane | Bus bays reduce the delay in both peaks | No, this is kerb space |
| Parking on the arterials | Not settled: no parking survey exists, and removing the assumed parking did not help | No |

**Signals do not create capacity.** When demand exceeds capacity, signal control spreads the queues and
limits the damage. The rest of the problem needs kerb space, fewer conflicts, or fewer cars.

## 3. Options

Change of the total delay against plans like today's, with the 95 % confidence interval. "Clear" means
statistically clear after correction for the number of comparisons. Cost tier, complexity and risk are our
engineering judgement (ASSUMPTION), not a cost estimate.

<!-- auto:appraisal -->
<!-- /auto -->

All numbers: [results v2.0](../../ai/reports/results_v2.0/REPORT.md).

## 4. Recommended package

Each step is useful on its own, and each is compared with today's plans on today's streets.

<!-- auto:steps -->
<!-- /auto -->

Street works need a field decision. The simulation assumes bus bays at all ESHOT stops on the modelled
lines, which is the upper bound.

## 5. From simulation to the street

| Phase | Duration | What happens | Go on if |
|---|---|---|---|
| 0: data | 1–2 months | The municipality provides the data below; the twin is calibrated again | GEH < 5 in 85 % of the intervals at the counted points |
| 1: shadow mode | at least 4 weeks | The controller computes, nothing is actuated; its decisions are compared with the real plans | No safety-limit violation in the log, and the detectors are available at least 95 % of the time |
| 2: supervised pilot | at least 2 weeks per arm | One or two intersections, hardware interlock active, operator present in the peaks | The success criteria below |
| 3: scale-up | stepwise | One intersection at a time, then the corridor | Each step repeats the phase 2 check |

**Data for phase 0** (from İzBB and İZUM): signal plans, offsets and controller types; turning counts at the
six intersections, also in the evening; detector data and the exact count positions; bus-stop positions
and dwell times; a parking survey; incident logs.

**How phase 2 is measured.** Days alternate between the current plan (A) and the new control (B), with
matched weekdays and at least two weeks of each. Holidays, incidents and rain are recorded, not removed
afterwards. The criteria are written down before the first day.

| What | How it is measured | Success | Roll back |
|---|---|---|---|
| Delay on the approaches | Cameras or detectors, control delay per vehicle | 95 % interval shows at least half of the simulated gain | Worse than A on 3 B-days in a row |
| Corridor travel time | İzBB travel times | Shorter, interval excludes zero | More than 10 % longer on any B-day without an incident |
| Side streets | Longest wait per cycle | At most 20 % longer than under A | Any waiting vehicle held longer than 180 s |
| Buses | ESHOT vehicle positions | Not slower | More than 10 % slower over a week |
| Safety | Controller log and interlock | 0 violations | **Any** violation: local plan immediately |

The hardware interlock and the watchdog stay above the software in every phase. If the link fails, the
intersection returns to its local plan. The interlock itself is part of the hardware work package (pending:
Tolga).

## 6. What it could be worth

Only the two simulated 90-minute windows of a working day are counted, and nothing is extrapolated to the
rest of the day. The ranges combine the confidence interval of the simulation with every input range.

<!-- auto:impact -->
<!-- /auto -->

| Input | Range | Source |
|---|---|---|
| Working days | 240–250 | ASSUMPTION |
| Persons per vehicle | 1.2–1.5 | ASSUMPTION; bus passengers are not counted |
| Value of one hour | 30–100 % of the labour cost of 45,777 TL per month | TÜİK labour cost statistics 2024; shares after World Bank note TRN-15 (2005) |
| Fuel | 76.20–87.33 TL per litre | Pump prices in Izmir, 2026-12-19 |

Wages are from 2024 and fuel prices from December 2026. Costs are not part of this estimate: the CAPEX and
OPEX analysis is a separate work package (pending: Ayça).

## 7. Limitations

- **The twin is not a perfect copy.** It serves 87–89 % of the two morning counts and misses the usual
  accuracy target (GEH) in both peaks. There is no evening count inside the area. One of three observed
  speeds is far off ([validation report](../../simulation/validation/REPORT_v2.md)).
- **"Today's plans" are assumed.** The real plans are not known to us. If they are better than ours, the gain
  is smaller. The comparison with re-timed plans (B1) does not depend on this.
- **Drivers do not adapt.** Faster streets may attract more cars, and banned turns may move traffic to
  streets outside the area.
- **Not modelled:** pedestrians, the tram, cyclists, two-wheelers between lanes, weather.
- **Perfect counts are assumed** in the main results. Failures are tested separately. Our own camera count
  finds 71 % of the vehicles on one midday recording, which is not enough to control a signal.
- Camera data never drives the signal control in this project. It only sets simulated demand.
