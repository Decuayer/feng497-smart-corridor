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
| 1 congested twin v2 | in progress | v1 diagnosed at 100 % of the counts: priority merges starve side roads, arterial crossings lack signals |
| 2 strategies | open | |
| 3 evaluation | open | Pre-register before the final runs |
| 4 recommendation | open | |
| 5 dashboard | open | |
| 6 data | open | Today is Saturday: the next live window is Monday 2026-12-21 09:00 |
| 7 presentation, QA, PR | open | |

## Phase 1 findings so far (AM, 100 % of both counts requested, seeds 1000/1001, 75 simulated min)

Prototype scripts and patches: `_local/congestion/` (gitignored). Not yet in `simulation/`.

1. **Demand routes were the main fault.** v1 met the Fevzi Paşa count by sending 2,490 of 3,464 veh/h
   through one-lane alleys (871., 900., 898. Sokak, v/c 1.38). Replacement: a linear programme over
   arterial cordon routes, counts first, limited by lane, green share and turn capacity,
   alternating with Webster timing.
2. **Network defects.** Priority merges starve side roads (zipper instead); 16 crossings need a signal;
   Cumhuriyet → Talatpaşa used one of two lanes; Fevzi Paşa × Gaziler was split into four nodes with
   0–22 m stubs.
3. **`tau` must not be below the step length (1 s).** tau 0.9 gave about 23,000 teleports (collisions)
   and a false 41 km/h. Such runs are invalid.
4. **Rerouting** (60 % of drivers, every 180 s) removes most deadlocks but moves flow off the counted
   streets. ASSUMPTION, to be calibrated.

| Network + demand (entry load 0.5, no rerouting) | Arrived | Teleports | Speed km/h | Fevzi Paşa veh/h per 15 min (count 3,463) |
|---|---|---|---|---|
| LP demand, edge limits | 10,187 / 10,203 | 180 / 265 | 10.9 / 10.7 | 900–2,316 |
| LP demand, turn limits | 10,464 / 10,323 | 276 / 308 | 13.6 / 12.8 | 632–2,088 |
| + the two junction fixes (v3) | 12,728 / 12,677 | 105 / 118 | 18.1 / 17.6 | 2,220–2,720 |

**Not calibrated yet:** Fevzi Paşa is at about two thirds of its count, Cumhuriyet at about 1,200 of
1,872 (the programme itself requests only 1,237 there). Next: the remaining stubs and lane defects
(v4), then move the method into `simulation/tools/corridor_twin` as `izmir_twin_v2`.

## Live-minute ledger (cap 120 min for this task)

| Date | Session | Minutes |
|---|---|---|
| – | none yet | 0 |

## Power

The Mac started on battery at 14 % (20:41) and has been on mains since about 20:43. Check
`pmset -g batt` before every long job; run long jobs under `caffeinate -i`.
