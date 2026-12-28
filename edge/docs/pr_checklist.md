# PR checklist: feat/edge-live-ingest -> develop

Prepared 2026-12-12. `origin/develop` was merged in (no conflicts: it changed only `ai/` and the root README); nothing was rebased.

## State

- 30+ small Conventional Commits, almost all `edge/`. Outside `edge/`:

| File | Change | Reviewer |
|---|---|---|
| `backend/mqtt/acl.template` | `edge` may write, `backend` may read `edge/cameras/+/observation` and `.../health` | Approved by Demir as project manager; Ario FYI, no review needed |
| `shared/contracts/mqtt_topics.md` | the two topics above, marked DRAFT | Ario FYI |
| `.github/workflows/ci.yml` | edge job: check that OpenCV loads on Linux | Demir |
| `.env.example` | `EDGE_MQTT_*` block | Ario (broker settings) |
| `.gitignore` | edge block: local stream URLs, camera state, raw probe results | Demir |

## Reviewers

- **Nihat Efe Kargı** (edge owner): everything under `edge/`, especially `docs/handoff_notes_2026-12-12.md`. His GitHub handle is to be added once he has collaborator access.
- **Ario**: FYI only (ACL, topic names, DRAFT schemas), approved by the project manager.
- **Öykü**: FYI, the camera-to-SUMO lane mapping in `configs/roi/README.md`.
- CODEOWNERS still lists `@Decuayer` for every path.

## Tested

- Offline suite after the merge: 160 passed, 1 skipped (live); ruff and black clean; contracts valid. Real YOLOv8n and a real Mosquitto are covered locally; CI skips both (no Ultralytics, no broker on the runner).
- ACL: real template on a local Mosquitto (allowed topics delivered, others denied); backend tests 120 passed, its 2 Docker tests skipped (Docker was not running).
- Soak, 60 min offline with forced outages: recovery, telemetry, preview, recorder and clean shutdown pass; one connection leak found and fixed. The process-memory check still fails (footprint +17 MB in an hour, Python heap flat): see `docs/live_vision.md`.

## Not tested, say so in the PR

- The CI step that loads OpenCV on Linux (first run is the PR's).
- The backend broker tests in Docker with the new ACL.
- Drawing lanes by hand in the roi-tool window (the window opens and closes on macOS; the logic is unit-tested).
- `scripts/daytime_session.sh` against the real server (tested with a stand-in only).
- Any live run longer than 8 minutes, any camera other than TEKEL MEYDANI live. Daylight was tested once (6.6 min, 2026-12-12).
- `--blur-plates-faces` (interface only) and the Jetson/TensorRT path.
- Native memory over runs longer than 2 hours, and the soak with `--yolo` or on a Jetson.
- The session-rotation rule against the real server (tested on the fake server only), and the lane figures in a live run (so far a replay of saved detections).

## Open decisions to mention

- Stream licence: waiting for İzBB (summary in `edge/reports/probe/izbb_summary_2026-12-11.md`).
- The 6-hour probe and any live run beyond one camera: not approved.
- Ultralytics is AGPL-3.0 and optional (ADR 0001).
- Directions of `tekel-meydani` lanes 1–2: `TBD`. SUMO gives straight (lane 1) and straight or left (lane 2); the road markings are not checked yet.
- The lane mapping of `tekel-meydani` (Talatpaşa `north_east_2_1/2`, link to Ziya Gökalp `north_east_1`) was approved by Demir on 2026-12-12.
