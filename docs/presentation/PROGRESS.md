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

Retrained on the twin (izmir_twin_v1 after the route-ordering fix, 2026-12-18 06:02–07:08, DQN
150 episodes, IPPO 300 episodes, all rc=0). These are the policies of results v1.0; the demo
loads seed 0 (ASSUMPTION: seed 0 chosen before the evaluation, not the best seed).

| Path | sha256 |
|---|---|
| `dqn/izmir_twin_v1/twin1_dqn_seed0/model_final.pt` | `104fd61ae48ed1ac92651a41a9b91170b0e95d6e8dfeb9cb9f8d3c89c134566e` |
| `dqn/izmir_twin_v1/twin1_dqn_seed1/model_final.pt` | `8272b10d1d56017c157558f349b6be6bb097dab7b26b8bc9ef846cca4d074be2` |
| `dqn/izmir_twin_v1/twin1_dqn_seed2/model_final.pt` | `e3c29409d801cd3cc81823e87b292131476f4279b9b3915564ed15369b33b4f4` |
| `ppo_ippo/izmir_twin_v1/twin1_ppo_seed0/model_final.pt` | `d4bf878a87889a71deab84ad4eeadf8e52d6fb1358592d5b7033371721eb49ce` |
| `ppo_ippo/izmir_twin_v1/twin1_ppo_seed1/model_final.pt` | `282781183f591d3164446ce323530fb71a4d17a904a9ae0ab08b5ed91646472d` |
| `ppo_ippo/izmir_twin_v1/twin1_ppo_seed2/model_final.pt` | `212af9914aaec4c426dd3626046b8e02e8dab331a16e23931fddd436639d26be` |

## Live-minute ledger (cap 120 min, sessions ≤ 45 min, 09:00–17:00 Istanbul, weekdays)

| Date | Session | Minutes | Result |
|---|---|---|---|
| – | – | 0 | – |

## Phases

| Phase | Status | Notes |
|---|---|---|
| 0 inventory, gap register | done | baseline green except G19 (fixed); wip branch reviewed: ramp report, fleet fix, compose fix kept; nothing in it was a local-only hack |
| 1 digital twin (`simulation/`) | done, validation NOT met | `izmir_twin_v1` (e410fd2). **Route-ordering bug found and fixed (2b0041d):** unsorted route files lost ~60 % of the demand, the buses and the incident. Rescanned: entry am 0.15 / pm 0.15 / off-peak 0.38, observed share 0.25 / 0.25 / 0.5. Validation (3 seeds): all scenarios gridlock-free; GEH<5 0 % vs full counts; travel-time APE 45 / 16 / 103 %. Deviation: the netbuild pipeline was reused in `simulation/tools/corridor_twin`, ai consumes the built files (ASSUMPTION, reported) |
| 1 retraining | done | first run (02:24–04:28) was on the buggy demand and is discarded; rerun 06:02–07:08, six policies rc=0, sha256 above |
| 2 flow counting (`edge/`) | code done | tracking + count lines (a9a2cd7), contract `flow` (7dd1904), backend (0015b47), dashboard (d5cf927), live edge (8711b80). Accuracy: pending hand count of the recordings |
| 2b detection model | done except Tekel | 34dc708: fine-tune on Open Images (ambulance recall 0.80, AP50 0.85; cars worse than COCO 0.50 vs 0.59), ONNX/CoreML export + parity (211/211), Mac latency p95 15.7–19.8 ms, TensorRT scripts (pending hardware), runtime switch. Ambulance seen → backend log event only (f3f9525). Pending: Tekel pseudo-labels + hand-checked sample, fire-truck data |
| 3 live recording | scheduled | recorder task waits for 09:00 (sessions 09:00, 12:00, 16:10); log `data/raw/tekel_flows/recorder_2026-12-18.log` |
| 4 camera → twin | code done, waiting for data | `corridor_twin camera <session>` builds `camera_calibrated_<date>_<session>` with GEH per 5-min bin (33c30b3; tested on a synthetic session only: GEH<5 in 67 % of bins, 26.9 % of entering demand from the camera); ai fixtures derived automatically; live twin mode (1086f7a): REST bins → extra vehicles on the camera edges, offline → profile + log event, isolation tests (unit + SUMO) |
| 5 evaluation v1.0 | green wave done; controller eval running | **Green wave** (6922e22): 7 variants on training seeds 2000–2009, kept by rule `eta_margin_6` + `preclear_all_11`; held-out 1000–1009: reference 10.4 %, best `combined` **19.4 %** (×1.0) / 22.4 % (×1.5) median EV transit saved, p = 0.002; **≥ 50 % not reached**; 0 safety violations, 0 induced gridlocks. `eta_lead_4` and `flush_long` had no effect. Webster sweep done (best 1600 veh/h/lane base ×1.0 and am_peak, 1800 otherwise); held-out eval started 07:10 (`_local/logs/eval_v1.log`) |
| 6 runtime control | done (core) | contract + backend (2eb03c3), bridge (a6fed1e): switch at phase boundary, checkpoint fallback to Webster, scenario/speed/dispatch/reset, runtime in ai/status. e2e through the broker done (b525c16, `test_control.py`) |
| 7 dashboard | done (core) | 452bb9f: tabs Overview / Live control (control bar, ETA) / Before-after (canvas replay, 60 fps interpolation) / Green wave (time–space) / Camera → twin (badges, no images) / Results (scorecard, CIs); light/dark/system, EN/TR; lint, typecheck, 106 vitest, build pass. Note: 337ab76 already carried the `git mv` of Dashboard.tsx, so the dashboard does not build at that single commit |
| 8 one-command demo | done (fresh clone test pending) | c7e8b02 `make demo/demo-check/demo-stop/demo-data/demo-live-camera/checkpoints`; G18 fixed (ca6658a, b525c16); configurable ports, no fixed container names; 19/19 e2e on the demo profile (project corridor-pr, ports 18000/13000/11883) |
| 9 presentation pack | tooling done | `make presentation` (e81e74c, dd2b48a): architecture, pipeline, Tekel lane map, time–space, scorecard, learning curves, EV with/without, safety matrix, detection, latency, twin validation; GIFs drawn from recorded runs (no ffmpeg / sumo-gui). Time–space distance bug fixed (e89d614). Texts (summary, Turkish demo script, slides) after the numbers |
| 10 QA, PR, merge | todo | |

## Next step

When the evaluation finishes: `python -m corridor_ai.reporting.results_v1_0`, commit
`ai/reports/results_v1.0`, regenerate demo data with DQN, `make presentation`, write the texts.
At 09:45 / 12:30 / 16:55 count the recorder sessions offline and build the camera-calibrated
scenarios (Phase 4 data).

## Open problems

- The twin carries only ~30 % of the observed AM counts without gridlock (junction capacity at
  unsignalised merges). Reported, not hidden; listed first in `simulation/HANDOFF.md`.
- Open Images has no fire-engine box class: fire_truck needs another open source or stays null.
