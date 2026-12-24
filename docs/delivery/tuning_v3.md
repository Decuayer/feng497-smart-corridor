# Tuning log: strategies on izmir_twin_v3

Seeds 2000-2002 only. Every rule is written before its runs; every tried value is reported.
v3 is the second twin (it did not validate better than v2, see simulation/validation/REPORT_v3.md).

1. **B1 cycle.** 90, 100, 120 s per period (the grid of v2) on am_peak_100, pm_peak_100, offpeak. The
   lowest mean total delay per period wins.
2. **S1-fair.** After 1, with the B1 plans fixed. Grid: wait_s 30, 60, 120; max_red_s 90, 120; plan_bias 0,
   0.25, 0.5, on am_peak_100 and pm_peak_100. Among the settings whose side-street p95 waiting is not
   above B0 in either peak, the lowest total delay wins. If none qualifies, the one with the lowest
   side-street p95 wins and the goal is reported as missed.

## Results

**1, first grid (B1 as in v2).** Total delay in veh-h, mean of 2000-2002:

| Period | B0 | B1 90 s | B1 100 s | B1 120 s |
|---|---|---|---|---|
| am_peak_100 | **1,843** | 2,351 | 2,593 | 3,192 |
| pm_peak_100 | **1,161** | 2,177 | 1,798 | 1,985 |
| offpeak | **809** | 1,297 | 895 | 840 |

B1 lost to B0 in every cell. Cause, from an edge-level comparison of one evening run: the common cycle does
not suit some lights. The 60 s cap leaves unused green to empty side streets, and three busy phases in front
of Çankaya get too little (load 1.29). Also, the demand of the twin is solved on the B0 plans, which
favours B0 by construction.

**1b, changed design, rule written before its runs.** A light that the common cycle loads above 0.85
runs its own cycle (`b1.own_cycle_above`). Same grid, same rule. This is a second attempt on the same seeds
and is reported as such; if B1 still loses to B0, that is the result.

| Period | B0 | B1 90 s | B1 100 s | B1 120 s |
|---|---|---|---|---|
| am_peak_100 | **1,843** | 2,157 | 2,629 | 1,982 |
| pm_peak_100 | **1,161** | 1,838 | 1,583 | 1,504 |
| offpeak | 809 | 1,216 | 915 | **750** |

120 s wins in all periods, at the edge of the grid. B1 is still 8 % worse than B0 in the morning and 30 %
worse in the evening, and 7 % better off-peak. No third attempt. Consequence: on v3, B0 is the reference to
beat in the peaks, and `s1_fair` and `s3_select`, which lean on the B1 plan, start with a handicap.

**Sensitivity test: does the demand favour B0?** Written before its runs. The demand programme takes the
capacity of every street from the B0 greens (v2 and v3), so its traffic fits B0. `*_planfree` solves the same
counts and entry loads with the green shares free within the signal limits. It moves 13 % (morning) and 17 %
(evening) of the traffic to other streets and carries 2 % and 9 % less in total, so only the ranking within
one demand can be compared. B0, B1 (120 s, designed on the plan-free demand) and S1 run on 2000-2002.

- If B0 still wins in both peaks, the ranking on v3 does not come from this coupling.
- If B1 or S1 beats B0 there, the ranking on v3 depends on an assumption nobody can check, and v3 must not be
  used to say which strategy is best.
- B0 was not designed for the plan-free demand, so this test leans against B0, as the normal one leans for it.

**2, S1-fair.** Mean of 2000-2002; delay in veh-h, side-street p95 waiting in s. All 18 settings:

| Setting | Delay am | Delay pm | Side p95 am | Side p95 pm |
|---|---|---|---|---|
| **B0** | 1,843 | 1,161 | 205 | 241 |
| S1 | 2,408 | 1,443 | 366 | 331 |
| wait 60, red 120, bias 0 | 2,046 | 1,456 | 341 | 303 |
| wait 30, red 120, bias 0.5 | 2,255 | 1,384 | 345 | 309 |
| wait 60, red 120, bias 0.25 | 2,231 | 1,453 | 346 | 329 |
| wait 30, red 120, bias 0 | 2,173 | 1,517 | 338 | 312 |
| wait 30, red 120, bias 0.25 | 2,181 | 1,550 | 355 | 336 |
| wait 30, red 90, bias 0.25 | 2,212 | 1,554 | 283 | 269 |
| wait 120, red 120, bias 0 | 2,444 | 1,335 | 345 | 318 |
| wait 120, red 120, bias 0.25 | 2,293 | 1,490 | 355 | 339 |
| wait 120, red 90, bias 0 | 2,304 | 1,487 | 287 | 272 |
| wait 60, red 120, bias 0.5 | 2,329 | 1,512 | 376 | 295 |
| wait 120, red 120, bias 0.5 | 2,342 | 1,554 | 348 | 331 |
| wait 120, red 90, bias 0.25 | 2,440 | 1,616 | 285 | 276 |
| wait 60, red 90, bias 0.5 | 2,394 | 1,735 | 297 | 268 |
| wait 120, red 90, bias 0.5 | 2,549 | 1,591 | 283 | 272 |
| wait 30, red 90, bias 0.5 | 2,510 | 1,742 | 281 | 281 |
| wait 60, red 90, bias 0 | 2,638 | 1,629 | 279 | 292 |
| wait 30, red 90, bias 0 | 2,650 | 1,668 | 300 | 273 |
| wait 60, red 90, bias 0.25 | 2,688 | 1,802 | 305 | 250 |

No setting keeps the side streets at the B0 level, so the fallback of the rule applies: the lowest
side-street p95 (mean of both peaks) is wait 30, red 90, bias 0.25 (276 s against 223 s under B0). **The goal
of the fair variant is missed.** It does cut the side-street waiting of plain S1 (349 s), but like S1 it has
more total delay than B0 in both peaks.

**Result of the sensitivity test on v3.** Total delay in veh-h, seeds 2000 / 2001 / 2002:

| Plan-free demand | B0 | B1 | S1 | S1-fair |
|---|---|---|---|---|
| Morning, mean | 2,797 | **2,455** | 2,963 | 2,959 |
| Morning, seeds | 2,048 / 3,461 / 2,883 | 2,571 / 2,359 / 2,435 | 3,018 / 3,100 / 2,771 | 2,463 / 2,557 / 3,857 |
| Evening, mean | 2,452 | **1,382** | 2,103 | 2,466 |
| Evening, seeds | 2,363 / 2,178 / 2,815 | 1,359 / 1,224 / 1,562 | 1,947 / 1,857 / 2,506 | 2,304 / 2,193 / 2,903 |

B1 beats B0 in both peaks (in the morning in two of three seeds), while B0 beats B1 on the normal demand. By
the reading fixed above, **v3 must not be used to say which strategy is best.**

**The same test on v2**, because its demand is built the same way. Reading, fixed before the runs: B1 and S1
are as tuned for v2. If both still beat B0 in both peaks, the v2.0 finding "re-timing and S1 help" is robust
to this assumption. Any ranking that flips is reported next to the v2.0 headline.

**Result on v2.** Plan-free demand, total delay in veh-h, change against B0 paired by seed:

| | B0 | B1 | S1 |
|---|---|---|---|
| Morning | 3,703 | 3,583 (-3.2 %; seeds -6.8, +2.2, -5.7) | 3,453 (-6.8 %; seeds -3.9, -9.8, -6.2) |
| Evening overload | 5,380 | 4,746 (-11.8 %; seeds -13.3, -7.4, -14.7) | 4,301 (-20.0 %; seeds -21.4, -18.9, -19.8) |

Both still beat B0 on average in both peaks, so the v2.0 finding holds in direction. The gains are smaller than
the v2.0 headline (S1 -23.9 % evening, -9.6 % morning; B1 -18.4 % and -8.6 %). Three tuning seeds, no
confidence interval: the final run has to confirm it on held-out seeds.

**Consequence for the final run.** Strategies are ranked on v2, under both demand builds. v3 reports queues and
its two contradicting rankings, not a winner. The learned selection is trained on v2 for the same reason
(the task asked for v3; ASSUMPTION).
**3, S1-fair on v2.** Same 18 settings, same seeds and same rule as in 2, B1 as tuned for v2.0. Written before the
runs.

| Setting | Delay am | Delay pm (overload) | Side p95 am | Side p95 pm |
|---|---|---|---|---|
| **B0** | 2,342 | 3,620 | 204 | 390 |
| S1 | 2,088 | 2,644 | 367 | 519 |
| wait 120, red 120, bias 0 | 2,110 | 2,901 | 316 | 497 |
| wait 120, red 120, bias 0.25 | 2,208 | 2,810 | 362 | 579 |
| wait 120, red 120, bias 0.5 | 2,206 | 2,817 | 375 | 440 |
| wait 60, red 120, bias 0.25 | 2,205 | 2,912 | 347 | 528 |
| wait 30, red 120, bias 0.25 | 2,283 | 2,921 | 374 | 508 |
| wait 30, red 120, bias 0.5 | 2,285 | 2,942 | 425 | 596 |
| wait 60, red 90, bias 0.25 | 2,290 | 2,947 | 254 | 538 |
| wait 60, red 120, bias 0.5 | 2,315 | 2,940 | 331 | 779 |
| wait 120, red 90, bias 0.5 | 2,324 | 2,941 | 427 | 448 |
| wait 120, red 90, bias 0.25 | 2,379 | 2,897 | 320 | 506 |
| wait 120, red 90, bias 0 | 2,285 | 3,002 | 270 | 558 |
| wait 60, red 120, bias 0 | 2,265 | 3,117 | 328 | 734 |
| wait 60, red 90, bias 0.5 | 2,530 | 2,956 | 346 | 496 |
| wait 60, red 90, bias 0 | 2,410 | 3,079 | 262 | 512 |
| wait 30, red 90, bias 0.5 | 2,537 | 3,001 | 252 | 421 |
| wait 30, red 120, bias 0 | 2,466 | 3,085 | 557 | 513 |
| wait 30, red 90, bias 0.25 | 2,527 | 3,111 | 336 | 666 |
| wait 30, red 90, bias 0 | 2,600 | 3,084 | 381 | 445 |

Again no setting keeps the side streets at the B0 level in both peaks. The fallback picks wait 30, red 90,
bias 0.5 (side p95 336 s, mean of both peaks; B0 297 s, S1 443 s). It costs delay: +8 % against B0 in the morning,
-17 % in the evening overload. **S1-fair misses its goal on v2 too.** The option that protects side streets
is still B1.

**4, learned selection (`s3_select`), the one bounded attempt.** One bit per light: S1-fair or the B1 plan. Trained on
v2, am_peak_100 (the peak that rests on observed counts), 15 generations of 12, demand 80 to 110 %, training seeds
0, 1, 2 with their own SUMO seeds (2100+). No repeat with other settings. Written before the runs.

Result (score: delay against B1 plus 0.25 x side streets against B1, so B1 itself scores 1.25; lower is better):

| Training seed | Lights that keep the B1 plan | Score of the choice, first → last generation | Lights still undecided |
|---|---|---|---|
| 0 | 17 of 38 | 1.32 → 1.16 | 15 |
| 1 | 19 of 38 | 1.46 → 1.11 | 13 |
| 2 | 23 of 38 | 1.64 → 1.19 | 6 |

All three end below B1 on their own training seeds, so there is something to learn. They do not agree on it: only 8 lights
keep the plan in all three, and 31 of 38 do so in at least one. Expect a small and uncertain gain on new seeds. The
choices are in `ai/configs/strategies_izmir_twin_v2.yaml` (`select`), unchanged and without picking the best one.

**5, green wave for the ambulance.** v2.0 used one setting. Its wave reached 87 % of what is possible in the evening
overload, so there is little left to win. Tried here on B0, `pm_peak_100`, seeds 2000-2002: lookahead 4, 6, 8 and 12
lights with a margin of 20, 40 or 60 s, and a longer hold (180 s). Four of them also on the fastest route.

Rule, written after 11 of the 42 runs (seen by then: the two ceilings, and `none`, `wave` and `la4_m20` on seed 2000 only):

1. The lowest mean travel time on the corridor route wins.
2. Variants within 2 % of the lowest count as equal. Of these, the one with the lowest total delay of all traffic wins.
3. The fastest route is a second, separate result. Its gain is measured against the same route without a wave, never
   against the corridor route.

Result (30 trips per row, all arrived, no safety violation):

| Variant | Route | Mean time | Total delay of all traffic |
|---|---|---|---|
| no wave | corridor | 564 s | 3,609 veh-h |
| `wave` (v2.0) | corridor | 315 s | 3,635 veh-h |
| 4 lights, 20 s | corridor | 313 s | 3,767 veh-h |
| 6 lights, 20 s | corridor | 311 s | 3,773 veh-h |
| 6 lights, 40 s | corridor | 321 s | 3,858 veh-h |
| **8 lights, 60 s** | corridor | **294 s** | 3,959 veh-h |
| best possible (2 % of the traffic) | corridor | 282 s | - |
| no wave | fastest | 237 s | 3,578 veh-h |
| `wave` (v2.0) | fastest | 198 s | 3,632 veh-h |
| 6 lights, 40 s | fastest | 194 s | 3,667 veh-h |
| 8 lights, 60 s | fastest | 197 s | 3,756 veh-h |
| best possible (2 % of the traffic) | fastest | 158 s | - |

- By the rule, **8 lights with 60 s** wins. A lookahead of 12 lights and a hold of 180 s give exactly the same runs, so
  the smaller setting is kept (the rule did not cover a tie).
- It has a price that the rule only uses between equals: 21 s less for the ambulance than `wave`, for 9 % more delay of
  all other traffic (10 % more than without a wave). So the final run contains both, and both are reported.
- On the fastest route the same setting is used (`tuned_fast`), although 6 lights and 40 s was 3 s faster here.
