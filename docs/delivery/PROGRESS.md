# Final delivery: progress

Updated 2026-12-24 11:45 (Istanbul). Work can resume from this file.

| Milestone | State |
|---|---|
| M1 mobile app (#41) | Done, tag `demo-ready-M1` |
| M2 open PRs | #42, #43 merged. **#40 open**: a count-based test is ready in a local worktree, not pushed |
| M3 audit | Done (#44, tag `demo-ready-M3`); Turkish dashboard #45, weather recall #46 merged |
| M4 recordings, cameras | Morning peak recorded, counted and checked by hand (`edge/reports/flows`); 13 cameras reviewed; six more recorded for 10 min each, not counted yet. Branch `feat/edge-camera-review`, no PR yet |
| M5 twin v3 | v2 stays the official basis. Plan of results v3.0 **registered** (`9e70687`); 972 runs on seeds 1100-1111 running |
| M6 pilot areas | Done (#48, tag `demo-ready-M6`) |
| M7 evidence | Videos 1-6 exist (4 and 5 local only). Video 7, number check, deck and texts for v3.0 open |
| M8 final QA | Not started |

## Running jobs

- Recorder, detached: 16:10-16:55 Tekel. Status: `data/raw/edge_telemetry/schedule/status.json`. A server guard cancels every later slot; do not restart it then.
- Final run v3.0: `_local/final_v3.log`, resumable, `ai/runs/congestion/final_v3`, from the frozen copy `_local/v3_code`. Never edit that copy.

## Next steps

1. Count the six new recordings; PR of `feat/edge-camera-review`.
2. Results v3.0: report, figures, tables.
3. Deck, report, texts and videos from v3.0; video 7; number check in CI.
4. Afternoon recording: count, compare with the morning.
5. #40; M8.

## Branches

- Fully merged into `develop` (not deleted): chore/ci-aggregate, docs/ai-302-partially-met, feat/ai-302-rerun-spillback, feat/ai-demo, feat/ai-forecasting-llm, feat/ai-incident-alerts, feat/ai-marl-env, feat/ai-marl-training, feat/ai-onboarding-kit, feat/ai-osm-fixture-v1, feat/ai-results-report, feat/ai-webster-sensitivity, feat/backend-live-camera-feed, feat/edge-camera-fleet, feat/edge-live-ingest, feat/integration-presentation-ready, fix/ci-precommit-black, release/v0.1.0, wip/edge-ramp-followup.
- Not merged and without an open PR: feat/ai-emergency-corridor.
- Main checkout `../src`: its commit `ba81cf3` is in `develop`; so are its edits in `backend/docker-compose.yml` and `fleet/runner.py`. Its `edge/tests/test_fleet_runtime.py` differs from `develop`. Nothing there was touched.
