# Final delivery: progress

Updated 2026-12-24 09:10 (Istanbul). Work can resume from this file.

| Milestone | State |
|---|---|
| M1 mobile app (#41) | Done, tag `demo-ready-M1` |
| M2 open PRs | #42, #43 merged. **#40 open**: a count-based test is ready in a local worktree, not pushed |
| M3 audit | Done (#44, tag `demo-ready-M3`); Turkish dashboard #45, weather recall #46 merged |
| M4 recordings, cameras | Tekel morning recording running since 09:00; new cameras after the snapshots of 09:50 |
| M5 twin v3 | #47 merged, tag `demo-ready-M5a`: **not better than v2**, v2 stays the official basis (`simulation/validation/REPORT_v3.md`). Learned selection and ambulance variants running; plan and final run open |
| M6 pilot areas | Branch `feat/simulation-pilot-areas`: networks A and B, contracts DRAFT, selector in dashboard and app. Held-out comparison (`evaluation_plan_areas.md`), recordings and PR open |
| M7 evidence | `make evidence`, deck, report, videos 1-3 from v2.0. Videos 4-7, number check, texts for v3.0 open |
| M8 final QA | Not started |

## Running jobs

- Recorder, detached: 09:00-09:45 and 16:10-16:55 Tekel, 09:50-10:05 snapshots of 15 cameras. Status: `data/raw/edge_telemetry/schedule/status.json`. A server guard cancels every later slot; do not restart it then.
- Learned selection, training seeds 1 and 2: `_local/train_select2.log`, ends about 09:40.
- Ambulance variants: `_local/ev_sweep.log`, resumable, `ai/runs/congestion/ev_sweep_v2/runs.jsonl`.
- Long jobs run from frozen code copies in `_local/{train,eval,ev}_code`. Never edit those.

## Next steps

1. Pilot areas: held-out run, `area_results.json`, recordings, PR.
2. Learned selection and ambulance into `tuning_v3.md`; register `evaluation_plan_v3.md`; seeds 1100-1111; results v3.0.
3. After 10:05: look at the snapshots, choose the cameras for Friday.
4. Deck, report and videos from v3.0; number check; #40; M8.

## Branches

- Fully merged into `develop` (not deleted): chore/ci-aggregate, docs/ai-302-partially-met, feat/ai-302-rerun-spillback, feat/ai-demo, feat/ai-forecasting-llm, feat/ai-incident-alerts, feat/ai-marl-env, feat/ai-marl-training, feat/ai-onboarding-kit, feat/ai-osm-fixture-v1, feat/ai-results-report, feat/ai-webster-sensitivity, feat/backend-live-camera-feed, feat/edge-camera-fleet, feat/edge-live-ingest, feat/integration-presentation-ready, fix/ci-precommit-black, release/v0.1.0, wip/edge-ramp-followup.
- Not merged and without an open PR: feat/ai-emergency-corridor.
- Main checkout `../src`: its commit `ba81cf3` is in `develop`; so are its edits in `backend/docker-compose.yml` and `fleet/runner.py`. Its `edge/tests/test_fleet_runtime.py` differs from `develop`. Nothing there was touched.
