# Calibration log: izmir_twin_v3

Every attempt, in order. For REPORT_v3.md.

1. `s2`: 40 points, seeds 2000-2001. `s3`: 28 points in the best part, seeds 2000-2001.
2. `confirm`: s3 points 21, 6, 1, 22 on seeds 2010-2012. Scores 9.68, 9.00, 9.35, 9.71.
   Point 22 was taken because its flows fit best (mean GEH 6.2 / 3.4 / 2.2), **not** because of its
   score: it is the worst of the four there. This departs from the rule "among points that fit the
   counts, the one nearest to the observed speeds".
3. `load`: one entry load for all periods, scaled 1 : 0.851 : 0.803, six values, seeds 2000, 2001, 2010.
   0.38 had the best score (9.19), but not the best count fit (0.20 had).
4. Validation, look 1, seeds 3000-3004, load 0.38, plans designed for 0.38: mean GEH 11.7 / 9.7 / 5.6
   (12 / 28 / 48 % of intervals below 5). Worse than v2 in the morning (6.6, 38 %).
5. `design_entry_load: 0.254` was added **after seeing look 1**, without a sweep. Look 2, same seeds:
   7.9 / 4.5 / 2.5 (18 / 55 / 88 %). The seeds 3000-3004 are therefore tuning data now, and neither
   look counts as a validation.
6. Rule written before the next runs: design loads 0.20, 0.254, 0.32, 0.38 (= the morning load), each
   with rebuilt plans, seeds 2000-2002, everything else fixed; the lowest sweep score wins. Then one
   validation on the unused seeds 3100-3104, reported whatever it shows.

The evening GEH of v2 (22.6) is not comparable: v2 aimed at 1.14 x the morning count, v3 at 0.851 x.
7. Result of the rule in 6 (`calibration_v3_design*.json`):

   | Design load | Score | Mean GEH am / pm / off-peak |
   |---|---|---|
   | 0.20 | 9.43 | 10.7 / 5.3 / 3.3 |
   | **0.254** | **8.86** | 6.9 / 3.7 / 2.5 |
   | 0.32 | 11.08 | 11.4 / 9.6 / 2.3 |
   | 0.38 | 10.18 | 10.7 / 8.9 / 4.9 |

   0.254 wins. It was in the grid because look 2 had already shown that it works. The score does not
   change smoothly with the load: the result depends on which plan the alternation ends in.
