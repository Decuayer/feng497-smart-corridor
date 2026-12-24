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
