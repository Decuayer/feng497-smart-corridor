# Final delivery: progress

Updated 2026-12-24 12:50 (Istanbul). Work can resume from this file.

| Milestone | State |
|---|---|
| M1 mobile app (#41) | Done, tag `demo-ready-M1` |
| M2 open PRs | #42, #43 merged. **#40 open**: a count-based test is ready in a local worktree, not pushed |
| M3 audit | Done (#44, tag `demo-ready-M3`); Turkish dashboard #45, weather recall #46 merged |
| M4 recordings, cameras | #49 merged: morning peak and five more cameras counted, the demo replays seven recordings. Afternoon recording 16:10 still to count |
| M5 results v3.0 | Done on `izmir_twin_v2` (972 runs, 0 violations): `ai/reports/results_v3.0`, on the dashboard, in all texts |
| M6 pilot areas | Done (#48, tag `demo-ready-M6`) |
| M7 evidence | Deck, report chapter, texts on v3.0; number check in CI and `make evidence`; videos 1-6 done. Video 7 open |
| M8 final QA | Not started |

## Running jobs

- Recorder, detached: 16:10-16:55 Tekel. Status: `data/raw/edge_telemetry/schedule/status.json`. A server guard cancels every later slot; do not restart it then.

## Next steps

1. PR of `feat/ai-results-v3-report`.
2. Video 7 (dashboard and phone).
3. Afternoon recording: count, compare with the morning.
4. #40; M8.

## Branches

- Fully merged into `develop` (not deleted): chore/ci-aggregate, docs/ai-302-partially-met, feat/ai-302-rerun-spillback, feat/ai-demo, feat/ai-forecasting-llm, feat/ai-incident-alerts, feat/ai-marl-env, feat/ai-marl-training, feat/ai-onboarding-kit, feat/ai-osm-fixture-v1, feat/ai-results-report, feat/ai-webster-sensitivity, feat/backend-live-camera-feed, feat/edge-camera-fleet, feat/edge-live-ingest, feat/integration-presentation-ready, fix/ci-precommit-black, release/v0.1.0, wip/edge-ramp-followup.
- Not merged and without an open PR: feat/ai-emergency-corridor.
- Main checkout `../src`: its commit `ba81cf3` is in `develop`; so are its edits in `backend/docker-compose.yml` and `fleet/runner.py`. Its `edge/tests/test_fleet_runtime.py` differs from `develop`. Nothing there was touched.
