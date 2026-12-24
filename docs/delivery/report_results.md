# Methodology, results and discussion

Chapter for the FENG 497 report. All results come from the SUMO digital twin `{{twin}}`; none was measured on a
real traffic light. ± is a 95 % confidence interval.

## 1 Methodology

### 1.1 Digital twin

The road network of Alsancak–Konak comes from OpenStreetMap. It holds the six pilot intersections and the
signals around them, 38 lights in total. Private traffic is estimated with a linear programme: it finds route
flows that meet the municipal counts on Cumhuriyet Boulevard first, then an assumed load on the uncounted
entries, and never plans more than the capacity of a street or a turn. Buses follow the published ESHOT
timetable. Driver behaviour was calibrated within published ranges on separate seeds.

Today's signal plans are not public. The baseline B0 therefore uses plausible long-cycle fixed plans. This is an
assumption, and every "change against today" depends on it.

### 1.2 Strategies

| Id | Strategy |
|---|---|
| B0 | Long-cycle fixed plans, assumed for today |
| B1 | Fixed plans re-timed for the peak: Webster splits, one common cycle, offsets along the main flows |
| B2 | Vehicle actuation |
| S1 | Max-pressure: serve the phase with the longest queues whose exit streets still have room |
| S2 | Double DQN and IPPO, the learning methods of the first project phase, retrained |
| S3 | Congestion-aware multi-agent learning with a spillback penalty and a demand curriculum |
| S6 | Street works: bus bays, and no left turn from Gazi Osman Paşa Boulevard at Çankaya |

A phase machine sits between every strategy and every light. It enforces 10–60 s of green, 3 s of yellow, 1 s of
all-red and no conflicting greens. An independent monitor checks each simulated second.

### 1.3 Experiment

Parameters were tuned on seeds 2000–2002. The plan was registered in the repository before the final runs. The
evaluation then used {{n_seeds}} held-out seeds ({{seeds}}) and {{runs}} runs: 30 minutes of warm-up, a 60-minute
peak and 30 minutes of cool-down. All strategies see the same vehicles for a seed, so the comparison is paired.
Total delay is the primary measure. It includes vehicles that wait to enter the network, so a strategy cannot
look better by keeping traffic out. P-values are corrected with Holm's method.

## 2 Results

### 2.1 Quality of the twin

<!-- include simulation/validation/REPORT_v2.md # Targets -->

### 2.2 Delay

In the evening scenario max-pressure changes the total delay by {{pm_peak_100|s1_acyclic|delay|b0}} against B0
and by {{pm_peak_100|s1_acyclic|delay|b1}} against B1. Re-timing the fixed plans alone gives
{{pm_peak_100|b1|delay|b0}}. In the morning the changes are {{am_peak_100|s1_acyclic|delay|b0}} for max-pressure
and {{am_peak_100|b1|delay|b0}} for B1; max-pressure against B1 is {{am_peak_100|s1_acyclic|delay|b1}}.

![Total delay](presentation/figures/delay_vs_b0.png)

*Total delay of every strategy against today's assumed plans, {{n_seeds}} seeds, 95 % intervals.*

The learning controllers did not win. S3, the best of them, reaches {{pm_peak_100|s3|delay|b0}} in the evening and
{{am_peak_100|s3|delay|b0}} in the morning.

### 2.3 Side effects

Max-pressure helps the main flows at the cost of others. The 95th percentile of the delay in side streets is
{{pm_peak_100|b0|side_street}} s under B0, {{pm_peak_100|b1|side_street}} s under B1 and
{{pm_peak_100|s1_acyclic|side_street}} s under max-pressure. The control delay at the six pilots changes by
{{pm_peak_100|s1_acyclic|pilot_delay|b0}}.

### 2.4 Street works

With both street works, max-pressure reaches {{pm_peak_100|s1_acyclic&street_package|delay|b0}} in the evening and
{{am_peak_100|s1_acyclic&street_package|delay|b0}} in the morning; B1 reaches
{{pm_peak_100|b1&street_package|delay|b0}} and {{am_peak_100|b1&street_package|delay|b0}}. The model assumes that
every bus bay can be built, so these are upper bounds.

### 2.5 Emergency vehicles

<!-- include ai/reports/results_v2.0/REPORT.md # Emergency vehicles -->

### 2.6 Robustness

<!-- include ai/reports/results_v2.0/REPORT.md # Robustness of the package -->

### 2.7 Scorecard against the proposal

<!-- include ai/reports/results_v2.0/REPORT.md # Scorecard against the proposal -->

## 3 Discussion

**Signals do not create capacity.** Above about {{critical}} vehicles in the network, each further vehicle lowers
the number that gets through. Signal control can then only decide where vehicles wait and keep junctions
from being blocked. This explains why the largest gains come from combining signals with street works.

**Why a simple rule beats learning here.** In a congested network the useful information is local: which queue is
long, and is there room behind the light? Max-pressure uses exactly that. The learning controllers have to
discover the same rule from noisy, delayed rewards, and in congestion the effect of one light depends on all its
neighbours. This is a result for this network and this training budget, not a general statement about learning.

**What a city should do.** Re-timing the fixed plans needs no detectors and has the smallest side effects, so it
comes first. Max-pressure belongs in shadow mode and then in a supervised pilot, and only where longer waits in
side streets are acceptable.

## 4 Limitations

- Today's signal plans are assumed. Real plans could be better or worse than B0.
- No evening count inside the area is published. The evening demand scales the morning counts.
- Two errors in the twin were found after the evaluation. The evening factor was read from mixed rows and should be
  0.85 instead of 1.14, so the "100 %" evening scenario is an overload on the counted streets. In addition, 13 % of
  the evening demand starts and 25 % ends inside three junctions. All strategies faced the same traffic, so their
  comparison is fair, but absolute values must not be read as Izmir's evening peak.
- Drivers do not change their departure time or mode. Pedestrians and the tram are not modelled.
- The camera count misses vehicles: 46 % of a hand count are found live and 71 % offline. Camera data sets
  simulated demand only and never controls a signal.
- The response time of the hardware interlock and the cost analysis are pending.
