# Final delivery: progress

Updated 2026-12-24 16:35 (Istanbul). Work can resume from this file.

| Milestone | State |
|---|---|
| M1 mobile app (#41) | Done, tag `demo-ready-M1` |
| M2 open PRs | #42, #43 merged. **#40 open**: a count-based test is ready in a local worktree, not pushed |
| M3 audit | Done (#44, tag `demo-ready-M3`); Turkish dashboard #45, weather recall #46 merged |
| M4 recordings, cameras | Tekel morning peak and seven more cameras counted; nine cameras give no picture (asked again 13:01). Afternoon recording started 16:10; the server closed it and the guard stopped it after 6.7 min (4.3 observed, counted). 135.0 of 180 live minutes used; no further contact |
| M5 results v3.0 | Done (#50, tag `demo-ready-M5`): `ai/reports/results_v3.0`, 972 runs, 0 violations |
| M6 pilot areas | Done (#48, tag `demo-ready-M6`) |
| M7 evidence | Done: all seven videos, deck, report chapter, number check. Rebuilt after the afternoon count |
| M8 final QA | Soak, fresh clone, offline run, click-through, all suites: ok, see [FINAL_QA.md](FINAL_QA.md). Merged (#51). Open: tag `demo-ready-final` |

## Running jobs

None. The recorder stopped at 16:16 on the server guard (`data/raw/edge_telemetry/schedule/STOPPED`). Do not restart it.

## Next steps

1. Merge the PR of `feat/edge-afternoon-count`.
2. #40.
3. Tag `demo-ready-final`, final report.

## Branches

- Fully merged into `develop` (not deleted): chore/ci-aggregate, docs/ai-302-partially-met, feat/ai-302-rerun-spillback, feat/ai-demo, feat/ai-forecasting-llm, feat/ai-incident-alerts, feat/ai-marl-env, feat/ai-marl-training, feat/ai-onboarding-kit, feat/ai-osm-fixture-v1, feat/ai-results-report, feat/ai-webster-sensitivity, feat/backend-live-camera-feed, feat/edge-camera-fleet, feat/edge-live-ingest, feat/integration-presentation-ready, fix/ci-precommit-black, release/v0.1.0, wip/edge-ramp-followup.
- Not merged and without an open PR: feat/ai-emergency-corridor.
- Main checkout `../src`: its commit `ba81cf3` is in `develop`; so are its edits in `backend/docker-compose.yml` and `fleet/runner.py`. Its `edge/tests/test_fleet_runtime.py` differs from `develop`. Nothing there was touched.
