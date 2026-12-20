# PROGRESS: congested-Alsancak study

Resume with: "continue from docs/congestion/PROGRESS.md". Task brief:
`../claude-code-prompt-congestion-solution.md` (outside the repo). Branch
`feat/congestion-solution` (from `origin/develop` 7b84140), worktree `feng497-edge`.
Opening document: [problem_statement.md](problem_statement.md). Gaps:
[gap_register.md](../presentation/gap_register.md) (G23 onwards).

## Local environment (gitignored)

- Venvs in `_local/venvs/{ai,edge,backend,integration,tools}`; the simulation module uses `ai`.
  `export PATH="$PWD/_local/bin:$PATH"` before committing (pre-commit hooks).
- `_local/run_baseline.sh <tag>` runs every module's suite, lint and contract checks side by side;
  logs and exit codes in `_local/logs/<tag>_*.log`.
- Checkpoints: all 12 sha256 values match `docs/presentation/PROGRESS.md`.

## Phases

| Phase | Status | Notes |
|---|---|---|
| 0 inventory, problem statement | done | Baseline 2026-12-19: 968 tests passed, 2 skipped, 0 failed; contracts, ruff, black, file sizes clean; Docker up, ports free |
| 1 congested twin v2 | done | 100 % of the counts requested, no deadlock in 40 runs; GEH and two speed targets not met: [REPORT_v2.md](../../simulation/validation/REPORT_v2.md) |
| 2 strategies | done, 2 ablations training | Package chosen on the tuning seeds: S1 acyclic; alternative B1 ([plan, "Outcome"](evaluation_plan.md)). S3 holds a green for 20 s. Ablations without spillback penalty and without curriculum: `_local/logs/train/abl_*` |
| 3 evaluation | running | Plan registered in 6926c7d. 1,872 runs on seeds 1000–1011 since 2026-12-20 04:08, see "Final run" |
| 4 recommendation | texts drafted | Number tables are filled by `corridor_ai.reporting.recommendation`; summaries wait for the results |
| 5 dashboard | done | Checked in the browser with the live controls; final screenshots wait for the results |
| 6 data | counting and detection done | Recorder waits for Monday 2026-12-21 |
| 7 presentation, QA, PR | open | Texts need the final numbers |

## Final run

- `_local/final.sh <jobs>` runs the registered list from the frozen snapshot `_local/snap/final` (code of
  6926c7d) into `ai/runs/congestion/final/runs.jsonl`; log `_local/logs/final.log`. Started again, it
  continues after the finished runs. Use 7 jobs while the trainings run, 13 afterwards.
- The four S3 ablations need the checkpoints `s3_abl_no_spillback` and `s3_abl_no_curriculum`.
- Then: `python -m corridor_ai.reporting.results_v2_0 --runs ai/runs/congestion/final/runs.jsonl --out
  ai/reports/results_v2.0/results.json` and `python -m corridor_ai.reporting.recommendation`.

## Phase 1 result

Frozen on 2026-12-19. What the prototypes taught is in `FIXES.md` (F01–F16) and `REPORT_v2.md`. Two
rules to keep: `tau` must not be below the 1 s step (0.9 gave 23,000 false teleports), and sweep output
must not live in `.cache/build_v2`, which a rebuild empties.

## Phase 2 findings so far (tuning seeds 2000–2002 only, n = 3: no significance claimed)

Change of total delay against B0; rounds 4–7 in `_local/congestion/dev4..dev7`.

- **S1 max-pressure** −27 % PM, −11 % AM; **B1 retiming** −21 % PM, −8 % AM. S1 makes the side
  streets wait longer (95th percentile +33 % PM, +80 % AM); B1 does not.
- **S4 guard and S5 gating** do not help any strategy; both stay in the study as ablations.
- **S2 and S3 (first training)** are worse than B0: +10 % PM, +52 and +55 % AM. Training and evaluation
  use the same path; the switching rate is under test (round 8).
- **S6:** bus bays (−5 % PM, −12 to −15 % AM) and no left turns at Çankaya (−5 to −6 % PM, −13 to
  −14 % AM) help in both peaks: `street_package`. The Basmane ban helps S1 in the PM peak and hurts in
  the AM peak: rejected. The bans at Fevzi Paşa and Şair Eşref and the tunnel signal increase the delay.
- **With the street package** (against B0 on today's streets): B1 −29 % PM, −25 % AM; S1 −32 % PM,
  −34 % AM. B1 shortens the 95th percentile of the side-street delay (−55 % PM, −25 % AM), S1 lengthens
  it (+48 % PM, +113 % AM). Under S1 alone the mean control delay at the six pilots rises in the PM peak
  (+11 %). The trade-off belongs in the recommendation.
- **Why S2 and S3 lose:** without a hold they change the green about 160 times per light and hour, B0 and S1
  about 85 times. Retrained with a hold of 20 s, S3 reaches −3 % PM and +26 % AM; with 35 s +7 % and +37 %;
  with the queue reward +2 % and +39 %; IPPO +16 % and +18 %.
- **Green wave (PM):** ambulance −44 % under B0 and −46 % with S1 against today; the ceiling without
  yielding drivers is −50 %. Variants with yielding drivers need the ceiling `ceiling_yield`.

## Phase 6 so far

- **Counting accuracy (G1)** measured: live model recall 0.46, offline model 0.71 on the test window
  (`edge/reports/flows/`). The hand count is by Claude; a person should recount one window.
- **Car detection** fixed by a model per class: cars always come from the stock model, the fine-tuned one
  only adds ambulance. 88 of 94 test ambulances are labelled twice; a corrected table is in the report.
- **Camera scenario** rebuilt with the better counts: GEH < 5 in 36 % of the bins (74 % before, from counts
  that were too low). Not met; the peak scenarios do not use the camera.
- **Recording** of Monday 2026-12-21 (09:00–09:45, 16:10–16:55) waits in the background
  (`edge/scripts/record_flows.sh --date 2026-12-21 --peaks`, log `data/raw/tekel_flows/recorder_2026-12-21.log`).
  After a restart of the Mac or the session it must be started again.

## Live-minute ledger (cap 120 min for this task)

| Date | Session | Minutes |
|---|---|---|
| – | none yet | 0 |

## Power

The Mac started on battery at 14 % (20:41) and has been on mains since about 20:43. Check
`pmset -g batt` before every long job; run long jobs under `caffeinate -i`.
