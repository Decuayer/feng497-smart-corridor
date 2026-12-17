# PROGRESS: presentation-ready task

Resume with: "continue from PROGRESS.md". Task brief:
`../claude-code-prompt-presentation-ready.md` (outside the repo). Branch
`feat/integration-presentation-ready` (from `origin/develop` 6542a9e), worktree `feng497-edge`.
Gap register: [gap_register.md](gap_register.md).

## Local environment (gitignored, rebuild with `_local/venvs/setup.sh`)

- Per-module venvs in `_local/venvs/{ai,edge,backend,integration,tools}` (Python 3.14.4), the
  same per-module installs as CI. `_local/bin` holds `ruff`, `black` and a `python` wrapper (ai
  venv) for the pre-commit hooks: `export PATH="$PWD/_local/bin:$PATH"` before committing.
- `_local/run_unit_tests.sh <tag>` runs the unit tests of every module into `_local/logs/`.
- The unreviewed wip patch of 2026-12-16 is kept in `_local/wip-edge-ramp-followup/staged.patch`.

## Checkpoints (gitignored `ai/checkpoints/`, copied from the main worktree)

| Path | sha256 |
|---|---|
| `dqn/osm_corridor_v1/v1six_dqn_seed0/model_final.pt` | `72bc16fb96b09510674a587ded5da94a7037ed3e8d47cd0aea987ab0929dfbe7` |
| `dqn/osm_corridor_v1/v1six_dqn_seed1/model_final.pt` (best DQN) | `c233a9da05a655a2b36c72cdd8af5a1c6adf88076d8b4da3cd505b45aef6b213` |
| `dqn/osm_corridor_v1/v1six_dqn_seed2/model_final.pt` | `5953669483308ce97da9b2ae21077af6ac45f9a5be23da7c6c9bc2f13f1c7f81` |
| `ppo_ippo/osm_corridor_v1/v1six_ppo_seed0/model_final.pt` | `37929c9d9c5f14893229aac1c149e9b05e172b3382f570b62c35da7612d8c5ea` |
| `ppo_ippo/osm_corridor_v1/v1six_ppo_seed1/model_final.pt` (best IPPO) | `fb8eb903442a1e3835b7a3cc3d8640d5ac130bf10b53883c15462006bcf8fdff` |
| `ppo_ippo/osm_corridor_v1/v1six_ppo_seed2/model_final.pt` | `fe22f633b04ae626a41b663686a63b96e24d563bb8b4de31ceed033661d697d1` |

## Live-minute ledger (cap 120 min, sessions ≤ 45 min, 09:00–17:00 Istanbul, weekdays)

| Date | Session | Minutes | Result |
|---|---|---|---|
| – | – | 0 | – |

## Phases

| Phase | Status | Notes |
|---|---|---|
| 0 inventory, gap register | done | baseline green except G19 (fixed); wip branch reviewed: ramp report, fleet fix, compose fix kept; nothing in it was a local-only hack |
| 1 digital twin (`simulation/`) | done, validation NOT met | `izmir_twin_v1` committed (e410fd2). Scans: gridlock-free at 0.3 of AM/PM counts, 0.85 evening; runnable scenarios use am/pm 0.3, base 0.65 (×1.3 checked). GEH 0 % (AM), MAPE 86 %. REPORT: `simulation/validation/REPORT.md` |
| 1 retraining | running | `_local/run_training.sh` (lock `_local/locks/training.lock`), logs `_local/logs/train_twin1_*`; DQN 150 ep, IPPO 300 ep (horizon 3600), seeds 0–2, ~2 s/episode |
| 2 flow counting (`edge/`) | code done | tracking + count lines (a9a2cd7), contract `flow` (7dd1904), backend (0015b47), dashboard (d5cf927), live edge (8711b80). Accuracy: pending hand count of the recordings |
| 2b detection model | running | dataset `edge/scripts/detection/build_dataset.py` → `data/raw/detection/izmir_v1` (Open Images V7: 2,176 train / 242 val / 369 test images; 94 real ambulance boxes in test; **no fire-truck class in Open Images**). Training `_local/run_det_train.sh --name izmir_v1_public` (log `_local/logs/det_train_public.log`) |
| 3 live recording | scheduled | recorder task waits for 09:00 (sessions 09:00, 12:00, 16:10); log `data/raw/tekel_flows/recorder_2026-12-18.log` |
| 4 camera → twin | todo | `demand.build_hour(series=...)` takes per-interval camera counts; ADR 0008 written |
| 5 evaluation v1.0 | todo | |
| 6 runtime control | in progress | contract `ai_control` + `device_status.runtime`, backend endpoint, ACL, ADR 0009 committed (2eb03c3). NEXT: ai-bridge side (subscribe `ai/control`, controller switch at a phase boundary, checkpoints from AI_CHECKPOINT_DQN/IPPO with Webster fallback, scenario restart, speed, dispatch, runtime in `ai/status`), e2e tests |
| 7 dashboard | todo | |
| 8 one-command demo | todo | |
| 9 presentation pack | todo | |
| 10 QA, PR, merge | todo | |

## Next step

Finish Phase 6 (ai-bridge side; see the table) while the recordings and trainings run; check the
training logs (`_local/logs/train_twin1_*`, `_local/logs/det_train_public.log`) and record the checkpoint sha256; at
09:45 run the offline flows of the morning session and build the first camera-calibrated scenario
(Phase 4).

## Open problems

- The twin carries only ~30 % of the observed AM counts without gridlock (junction capacity at
  unsignalised merges). Reported, not hidden; listed first in `simulation/HANDOFF.md`.
- Open Images has no fire-engine box class: fire_truck needs another open source or stays null.
