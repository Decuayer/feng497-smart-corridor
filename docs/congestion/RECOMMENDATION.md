# Less congestion in Alsancak–Konak: recommendation to the municipality

Status: final, updated 2026-12-24 with results v3.0. Simulation study of the Izmir Smart
Corridor project (FENG 497). Nothing here is a field result, and nothing in the project commands a real
traffic light. Turkish version: [`presentation/recommendation_tr.md`](../../presentation/recommendation_tr.md).

## 1. Executive summary

In the peaks, more vehicles want to enter Alsancak–Konak than its streets can serve. We rebuilt this in a
digital twin and compared the options on the same traffic: 1,872 runs on 12 test seeds, with a plan
registered in advance and no violation of a signal safety limit.

**We recommend three steps, in this order:**

1. **Re-time the fixed plans now (B1).** It needs no new equipment. Total delay falls by 18 % in the evening
   peak and 9 % in the morning peak. Use it in the peaks only: off-peak, plans made with the same
   method were 11 % worse than today's.
2. **Decide on two street works:** bus bays, and no left turns from Gazi Osman Paşa Blv. at Çankaya. Together with
   B1 they cut the delay by 27 % in the evening and 25 % in the morning.
3. **Test adaptive control (S1, max-pressure) in a supervised pilot.** It had the lowest delay: 24 % less in the
   evening and 10 % less in the morning, or 32 % and 31 % with the street works.

**What S1 costs.** In the evening it beats B1 by 7 %; in the morning there is no clear difference. Its
worst side streets wait more than twice as long as under B1. Basmane gets much slower, and so does the
route from Yeşildere to Cumhuriyet Blv. It also needs working detectors:
with 10 % of them dead the gain is no longer clear, and single runs end up worse than today.
**A city that does not accept this should stay with B1 and the street works.**

**Ambulances.** A green wave shortens the trip by 45 % under today's plans. That is 87 % of what these streets
allow, and just below the 50 % target.

**Update, 2026-12-24 (results v3.0).** The evening demand above was built with a factor of 1.14 on the morning counts. The
daily totals of the same municipal data give 0.85. Every "evening" result here, and the yearly savings that use it,
therefore describe an overload about a third above a normal evening. A new registered evaluation (972 runs, new seeds)
used the right factor:

| Total delay against today's plans | Morning peak | Evening peak |
|---|---|---|
| B1, re-timed fixed plans | −9.6 % ± 4.0 | −4.4 % ± 3.5, not clear |
| S1, max-pressure | −12.7 % ± 5.0 | −6.2 % ± 2.6 |
| S3-select, learned choice of lights | −17.6 % ± 4.0 | −8.0 % ± 2.9 |

What changes in the advice:

- **Step 1 stays**, for the morning peak above all. In a normal evening the gain of B1 is not clear.
- **Step 3 now has two candidates.** S3-select learns which lights follow the queues and which keep a fixed plan. It had the
  lowest delay, and side streets did not wait longer. It was not tested with failing detectors, and its three trainings
  share only 8 of 38 lights. So: both in shadow mode and in a fault test first, then the better one in the pilot.
- The street works were not evaluated again. Their evening numbers hold for the overload only.

**All percentages come from a simulation** in which today's signal plans are assumed. The next step is therefore
data and a shadow test, not a switch-over (section 5).

## 2. Diagnosis

**What happens in the peaks.** The twin asks for 100 % of the counted morning traffic and 1.14 times that in
the evening. The streets cannot serve all of it. Above about 2,150 vehicles in the network, every further
vehicle lowers the number that get through. Under plans like today's, the evening stays above that point
for 66 of the 90 minutes we evaluate.

**Where it is worst.** Of the six pilot intersections, Basmane and Çankaya have the longest delays, followed
by Alsancak Station. Lozan and Montrö still flow. At 13 lights in the morning and 15 in the evening, a
full street ahead blocks the green for at least a minute in total.

| Cause | What the simulation shows | Can signals treat it? |
|---|---|---|
| Too much traffic for the streets | Vehicles wait outside the area in both peaks | **No.** Signals only decide who waits and where |
| Blocked junctions (spillback) | Green time is lost because the street ahead is full | Partly: in the evening, re-timed plans cut it by 45 %, S1 by 34 % |
| Signal timing | Re-timing fixed plans alone already lowers the delay | Yes |
| Conflicting movements | Without left turns from Gazi Osman Paşa Blv. at Çankaya the delay falls in both peaks; none of three other bans helped in both | Partly |
| Buses stopping in the lane | Bus bays reduce the delay in both peaks | No, this is kerb space |
| Parking on the arterials | Not settled: no parking survey exists. Parked cars on six streets changed the delay by 0 to 5 % (3 runs each) | No |

**Signals do not create capacity.** When demand exceeds capacity, signal control spreads the queues and
limits the damage. The rest of the problem needs kerb space, fewer conflicts, or fewer cars.

## 3. Options

Change of the total delay against plans like today's, with the 95 % confidence interval. "Clear" means
statistically clear after correction for the number of comparisons. Cost tier, complexity and risk are our
engineering judgement (ASSUMPTION), not a cost estimate.

<!-- auto:appraisal -->

| Option | Evening overload, delay | Morning peak, delay | Side streets p95, evening | Buses, evening | Cost tier | Complexity | Main risk |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B1: re-time the fixed plans | −18.4 % (−20.4 … −16.5), clear | −8.6 % (−11.4 … −5.8), clear | −27.2 % (−63.2 … +8.8), not clear | −35.9 % (−40.3 … −31.6), clear | quick win | low: new plans in the existing controllers | plans age when traffic changes |
| B2: vehicle-actuated | −12.5 % (−15.4 … −9.6), clear | +23.9 % (+19.3 … +28.5), clearly worse | +54.2 % (+9.9 … +98.5), not clear | −37.4 % (−43.2 … −31.5), clear | medium | medium: detectors on every approach | long greens feed full streets |
| S1: max-pressure, fixed order | −11.7 % (−14.8 … −8.6), clear | +9.8 % (+5.4 … +14.2), clearly worse | +40.0 % (+10.6 … +69.4), not clear | −35.5 % (−42.2 … −28.7), clear | medium | medium: queue counts on every approach | needs reliable counts |
| **S1: max-pressure** | −23.9 % (−27.4 … −20.4), clear | −9.6 % (−13.6 … −5.6), clear | +69.9 % (+35.0 … +104.9), not clear | −26.9 % (−35.3 … −18.5), clear | medium | medium: queue counts on every approach | side streets can wait longer; order of greens changes |
| S2: DQN (method of v1.0) | +7.9 % (+3.1 … +12.7), not clear | +50.2 % (+42.9 … +57.5), clearly worse | −41.9 % (−67.1 … −16.7), not clear | −13.4 % (−25.0 … −1.8), not clear | medium | high: training, monitoring, retraining | hard to explain; depends on the training traffic |
| S3: congestion-aware MARL | −5.3 % (−10.4 … −0.1), not clear | +19.7 % (+12.0 … +27.5), clearly worse | +1.4 % (−16.2 … +19.0), not clear | −12.8 % (−22.4 … −3.2), not clear | medium | high: training, monitoring, retraining | hard to explain; depends on the training traffic |
| S4: spillback guard, with S1 | −18.3 % (−22.8 … −13.7), clear | – | +46.9 % (+28.3 … +65.4), clearly worse | −34.5 % (−41.4 … −27.6), clear | quick win | low: a rule on top | can shorten a green that was still useful |
| S5: gating at the boundary, with S1 | −22.6 % (−26.0 … −19.2), clear | – | +93.0 % (+51.1 … +134.8), clearly worse | −29.7 % (−36.1 … −23.2), clear | medium | medium: area-wide vehicle count | moves the queue to the boundary |
| S6: street works (bus bays, no left turn at Çankaya), with S1 | −32.4 % (−36.6 … −28.2), clear | −31.3 % (−34.1 … −28.6), clear | +68.2 % (+26.6 … +109.9), not clear | −12.7 % (−20.4 … −5.0), clear | medium | medium: kerb works, signs, enforcement | needs a field decision; detours for left-turners |

<!-- /auto -->

All numbers: [results v2.0](../../ai/reports/results_v2.0/REPORT.md).

## 4. Recommended package

Each step is useful on its own, and each is compared with today's plans on today's streets.

<!-- auto:steps -->

| Step | Evening overload, delay | Morning peak, delay | Side streets p95, evening |
| --- | --- | --- | --- |
| B1: re-time the fixed plans | −18.4 % (−20.4 … −16.5), clear | −8.6 % (−11.4 … −5.8), clear | −27.2 % (−63.2 … +8.8), not clear |
| S1: max-pressure | −23.9 % (−27.4 … −20.4), clear | −9.6 % (−13.6 … −5.6), clear | +69.9 % (+35.0 … +104.9), not clear |
| B1: re-time the fixed plans + S6 | −27.1 % (−29.4 … −24.8), clear | −25.4 % (−28.7 … −22.1), clear | −24.6 % (−63.2 … +14.0), not clear |
| S1: max-pressure + S6 | −32.4 % (−36.6 … −28.2), clear | −31.3 % (−34.1 … −28.6), clear | +68.2 % (+26.6 … +109.9), not clear |

<!-- /auto -->

**What gets worse with S1** (evening peak, against today's plans):

| | Today | B1 | S1 |
|---|---|---|---|
| Delay per vehicle at Basmane | 57 s | 45 s | **131 s** |
| Yeşildere Cd. → Cumhuriyet Blv. | 9 min | 10 min | **15 min** |
| Altınyol → Kordon | 4.5 min | 4.4 min | **6.7 min** |
| Delay on the worst side streets (95th percentile) | 334 s | 243 s | **567 s** |

The spillback guard and gating at the boundary (S4, S5) did not improve S1. Learned controllers (S2, S3) did
worse than B1 in both peaks. None of them is part of the package. Switching only the six pilot intersections brought 3 %
or less in the evening: the gain needs the lights of the whole area.

Street works need a field decision. The simulation assumes bus bays at all ESHOT stops on the modelled
lines, which is the upper bound.

## 5. From simulation to the street

| Phase | Duration | What happens | Go on if |
|---|---|---|---|
| 0: data | 1–2 months | The municipality provides the data below; the twin is calibrated again | GEH < 5 in 85 % of the intervals at the counted points |
| 1: shadow mode | at least 4 weeks | The controller computes, nothing is actuated; its decisions are compared with the real plans | No safety-limit violation in the log, and the detectors are available at least 95 % of the time |
| 2: supervised pilot | at least 2 weeks per arm | One or two intersections, hardware interlock active, operator present in the peaks | The success criteria below |
| 3: scale-up | stepwise | One intersection at a time, then the corridor | Each step repeats the phase 2 check |

**What a small pilot can show.** One or two intersections can prove that the control is safe and works locally.
They cannot show the gain for the area: with only the six pilots, S1 changed the evening delay by 2 %, which is
not clear. That gain can only appear in phase 3.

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

| Quantity | B1: re-time the fixed plans | S1: max-pressure | S1: max-pressure + S6 |
| --- | --- | --- | --- |
| Vehicle hours saved per working day | 740 … 1,000 | 890 … 1,300 | 1,700 … 2,100 |
| Vehicle hours saved per year | 180,000 … 250,000 | 210,000 … 330,000 | 410,000 … 530,000 |
| Fuel saved per year (litres) | 260,000 … 460,000 | 390,000 … 660,000 | 660,000 … 980,000 |
| CO₂ avoided per year (t) | 610 … 1,000 | 890 … 1,500 | 1,500 … 2,300 |
| Value of the time (million TL per year) | 13 … 89 | 16 … 120 | 30 … 190 |
| Value of the fuel (million TL per year) | 20 … 40 | 29 … 57 | 50 … 85 |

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
