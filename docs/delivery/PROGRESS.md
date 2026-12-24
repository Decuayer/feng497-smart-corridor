# Final delivery: progress

Updated 2026-12-24 07:10 (Istanbul). Work can resume from this file.

| Milestone | State |
|---|---|
| M1 mobile app (#41) | Done, tag `demo-ready-M1` |
| M2 open PRs | #42, #43 merged. **#40 open**: a count-based test is ready in a local worktree, not pushed |
| M3 audit | Done (#44, tag `demo-ready-M3`); Turkish dashboard merged (#45); weather recall in #46, waiting for CI |
| M4 recordings, cameras | Recorder waits for 09:00; new cameras after the snapshots of 09:50 |
| M5 twin v3 | Built and validated: **not better than v2**, v2 stays the official basis (`simulation/validation/REPORT_v3.md`, `calibration_v3_log.md`). Strategy tuning runs (`tuning_v3.md`). Plan and final run open |
| M6 pilot areas | Not started |
| M7 evidence | First version from v2.0: deck, Word report, videos 1-3. `make evidence`, EVIDENCE.md, videos 4-7, number check open |
| M8 final QA | Not started |

## Running jobs

- Recorder, detached: 2026-12-24 09:00–09:45 and 16:10–16:55 Tekel, 09:50–10:05 snapshots of 15 cameras. Status: `data/raw/edge_telemetry/schedule/status.json` in the recorder copy (`_local/recorder/repo`). A server guard cancels every later slot; do not restart it then.
- Live minutes used of budget `final-2026-12`: 0 of 180.

## Next steps

1. S1-fair grid (`_local/tune_fair.log`), choose by the rule in `tuning_v3.md`; then the learned selection, the ambulance, `evaluation_plan_v3.md`, and only then seeds 1100-1111.
2. **Correct the evening claims from v2.0**: its evening demand used the factor 1.14, the daily totals give 0.851. Deck, report, README and dashboard must call it an overload scenario.
3. After 10:05: look at the snapshots, choose the cameras for Friday.
4. #46 when every check is green; #40.

## Branches

- Fully merged into `develop` (not deleted): chore/ci-aggregate, docs/ai-302-partially-met, feat/ai-302-rerun-spillback, feat/ai-demo, feat/ai-forecasting-llm, feat/ai-incident-alerts, feat/ai-marl-env, feat/ai-marl-training, feat/ai-onboarding-kit, feat/ai-osm-fixture-v1, feat/ai-results-report, feat/ai-webster-sensitivity, feat/backend-live-camera-feed, feat/edge-camera-fleet, feat/edge-live-ingest, feat/integration-presentation-ready, fix/ci-precommit-black, release/v0.1.0, wip/edge-ramp-followup.
- Not merged and without an open PR: feat/ai-emergency-corridor.
- Main checkout `../src`: its commit `ba81cf3` is in `develop`; so are its edits in `backend/docker-compose.yml` and `fleet/runner.py`. Its `edge/tests/test_fleet_runtime.py` differs from `develop`. Nothing there was touched.
