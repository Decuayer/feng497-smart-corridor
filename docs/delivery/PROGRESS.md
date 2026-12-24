# Final delivery: progress

Updated 2026-12-24 04:15 (Istanbul). Work can resume from this file.

| Milestone | State |
|---|---|
| M1 mobile app (#41) | All 15 defects fixed, driven on the iOS simulator in two sizes; mobile CI job green. Waits for #42 (unrelated edge tests), then merge |
| M2 open PRs | #40: upper limit good, lower limit fails on a stalled machine. #42: two more timing tests fixed |
| M3 audit | [AUDIT.md](AUDIT.md), in progress |
| M4 recordings | Recorder runs unattended (below); new cameras not started |
| M5–M8 | Not started |

## Running jobs

- Recorder, detached: 2026-12-24 09:00–09:45 and 16:10–16:55 Tekel, 09:50–10:05 snapshots of 15 cameras. Status: `data/raw/edge_telemetry/schedule/status.json` in the recorder copy (`_local/recorder/repo`). A server guard cancels every later slot; do not restart it then.
- Live minutes used of budget `final-2026-12`: 0 of 180.

## Next steps

1. Merge #42, bring `develop` into #41, merge #41, then #40 with the count-based test.
2. Audit items A06, A07, A08.
3. After 10:05: look at the snapshots and choose the cameras for Friday.

## Branches

- Fully merged into `develop` (not deleted): chore/ci-aggregate, docs/ai-302-partially-met, feat/ai-302-rerun-spillback, feat/ai-demo, feat/ai-forecasting-llm, feat/ai-incident-alerts, feat/ai-marl-env, feat/ai-marl-training, feat/ai-onboarding-kit, feat/ai-osm-fixture-v1, feat/ai-results-report, feat/ai-webster-sensitivity, feat/backend-live-camera-feed, feat/edge-camera-fleet, feat/edge-live-ingest, feat/integration-presentation-ready, fix/ci-precommit-black, release/v0.1.0, wip/edge-ramp-followup.
- Not merged and without an open PR: feat/ai-emergency-corridor.
- Main checkout `../src`: its commit `ba81cf3` is in `develop`; so are its edits in `backend/docker-compose.yml` and `fleet/runner.py`. Its `edge/tests/test_fleet_runtime.py` differs from `develop`. Nothing there was touched.
