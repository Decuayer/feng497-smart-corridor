## Answers to the registered questions

1. **Do B1 and S1 cut the total delay in both peaks?** S1 does (−12.7 % and −6.2 %). B1 does in the morning (−9.6 %);
   in the evening its −4.4 % is no clear difference.
2. **Does it hold when the demand is not fitted to today's plans?** In the evening overload yes. In the morning S1 keeps a
   smaller gain (−5.3 %), B1 has none that is clear.
3. **What is the price, and does S1-fair avoid it?** S1 makes the slowest side streets slower: +57 % in the morning and
   +105 % in the evening. S1-fair shows no clear rise there, but it also loses the gain: no clear change in either peak.
   As a compromise it failed.
4. **Does the learned choice of lights beat both?** In the morning yes, against B1 (−8.8 %) and against S1 (−5.5 %). In the
   evening neither difference is clear. Against today's plans it has the lowest delay in both peaks (−17.6 % and −8.0 %),
   with no clear rise on the side streets.
5. **How much faster is the ambulance?** The registered answer (tuned wave, today's plans, corridor route) is −45.7 %,
   −45.4 % and −49.0 %. The target of 50 % is missed in all three. An empty road would give 49 to 52 %.

## What speaks against the best results

- **The tuned wave is a bad trade.** It is 6 to 18 s faster than the wave of v2.0, but in the two peaks it adds 40 % to
  the delay of all other traffic; the wave of v2.0 has no clear price (+1 to +4 %). The demo keeps the wave of v2.0.
  Tuning had looked at the overload scenario only, where the price is 9 %.
- **S3-select has no clear gain on the morning demand that is not fitted to today's plans** (−2.6 % ± 4.2).
- **The learned choice is not stable.** Three trainings kept B1 at 17, 19 and 23 of 38 lights; only 8 lights are common to
  all. The result is the average over the three, not the best one.
- **Faults were tested for S1 only.** With 10 % of the detectors out its gain is no longer clear; with 30 % out, traffic is
  13.5 % worse than today. S3-select uses the same detectors and was not tested.
- B1 is worse than today's plans off-peak (+9.0 %): its peak plans must not run all day.

- **Still in the twin:** 13 % of the evening demand starts and 25 % ends inside three junctions. This is corrected only in
  `izmir_twin_v3`. All strategies met the same traffic.

## How this evaluation was made, including mistakes

- The runs were made on `izmir_twin_v2`. The task asked for v3, but v3 did not validate better (ADR 0014).
- The validation of the twin itself still misses its target: GEH < 5 on 38 % of the counted roads in the morning (target
  85 %). The results compare strategies with each other; they do not predict minutes in Izmir.
- While v3 was built, one demand parameter was changed after the validation seeds 3000–3004 had been seen. Fresh seeds
  (3100–3104) were then used once.
- The rule for choosing the ambulance wave was written after 11 of 42 sweep runs, and it did not cover a tie between three
  settings; the smallest was kept.
- The price of the wave for other traffic was promised in the plan. Its table was added to the analysis while the runs were
  going on, before their results were read.
