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
| 2 strategies | in progress | Rule-based strategies, KPIs and the runner work; tuning on seeds 2000–2002 in `_local/congestion/dev*` |
| 3 evaluation | open | Pre-register before the final runs |
| 4 recommendation | open | |
| 5 dashboard | open | |
| 6 data | open | Today is Saturday: the next live window is Monday 2026-12-21 09:00 |
| 7 presentation, QA, PR | open | |

## Phase 1 result

Frozen on 2026-12-19. What the prototypes taught is in `FIXES.md` (F01–F16) and `REPORT_v2.md`. Two
rules to keep: `tau` must not be below the 1 s step (0.9 gave 23,000 false teleports), and sweep output
must not live in `.cache/build_v2`, which a rebuild empties.

## Live-minute ledger (cap 120 min for this task)

| Date | Session | Minutes |
|---|---|---|
| – | none yet | 0 |

## Power

The Mac started on battery at 14 % (20:41) and has been on mains since about 20:43. Check
`pmset -g batt` before every long job; run long jobs under `caffeinate -i`.
