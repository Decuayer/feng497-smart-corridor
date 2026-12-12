# PR checklist: feat/edge-live-ingest -> develop

Prepared 2026-12-12 for Demir, who opens the PR. Nothing was pushed, merged or rebased.

## State

- Branched from `afe1837` (on `develop`). `develop` has 2 newer commits, both in `ai/` only: no overlap with this branch.
- 30+ small Conventional Commits, almost all `edge/`. Outside `edge/`:

| File | Change | Reviewer |
|---|---|---|
| `backend/mqtt/acl.template` | `edge` may write, `backend` may read `edge/cameras/+/observation` and `.../health` | **Ario** (owner of `backend/`): approved by Demir as project manager, needs Ario's review |
| `shared/contracts/mqtt_topics.md` | the two topics above, marked DRAFT | Ario, Nihat |
| `.github/workflows/ci.yml` | edge job: check that OpenCV loads on Linux | Demir |
| `.env.example` | `EDGE_MQTT_*` block | Ario (broker settings) |
| `.gitignore` | edge block: local stream URLs, camera state, raw probe results | Demir |

## Reviewers

- **Nihat** (edge owner): everything under `edge/`, especially the handoff section of `edge/README.md`.
- **Ario**: the ACL change, the topic names and the DRAFT schemas in `edge/contracts/`.
- **Öykü**: lane ids and compass approaches in `configs/roi/` once lanes exist (mapping to SUMO).
- CODEOWNERS still lists `@Decuayer` for every path: add the reviewers by hand.

## Tested

- Offline suite, ruff, black: see the last commit's report. Real YOLOv8n and a real Mosquitto are covered locally; CI skips both (no Ultralytics, no broker on the runner).
- ACL: real template on a local Mosquitto (allowed topics delivered, others denied); backend tests 120 passed, its 2 Docker tests skipped (Docker was not running).
- Soak, 60 min offline with forced outages: recovery, telemetry, preview, recorder and clean shutdown pass; one connection leak found and fixed. The process-memory check still fails (footprint +17 MB in an hour, Python heap flat): see `docs/live_vision.md`.

## Not tested, say so in the PR

- The CI step that loads OpenCV on Linux (first run is the PR's).
- The backend broker tests in Docker with the new ACL.
- Drawing lanes by hand in the roi-tool window (the window opens and closes on macOS; the logic is unit-tested).
- `scripts/daytime_session.sh` against the real server (tested with a stand-in only).
- Real detection quality in daylight, any live run longer than 8 minutes, any camera other than TEKEL MEYDANI live.
- `--blur-plates-faces` (interface only) and the Jetson/TensorRT path.
- Native memory over runs longer than 2 hours, and the soak with `--yolo` or on a Jetson.
- The session-rotation rule against the real server (tested on the fake server only), and the lane figures in a live run (so far a replay of saved detections).
- The camera-to-SUMO lane mapping of `tekel-meydani` (Talatpaşa `north_east_2_1/2`, link to Ziya Gökalp `north_east_1`): checked against the network geometry, not yet by Öykü.

## Open decisions to mention

- Stream licence: waiting for İzBB (summary in `edge/reports/probe/izbb_summary_2026-12-11.md`).
- The 6-hour probe and any live run beyond one camera: not approved.
- Ultralytics is AGPL-3.0 and optional (ADR 0001).
