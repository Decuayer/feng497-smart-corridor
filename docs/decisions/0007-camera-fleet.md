# ADR 0007: Camera fleet: every usable IZUM camera through one shared connection budget

- **Status:** Proposed (in use offline; the live budget needs a ramp test; to be reviewed by
  Nihat, Ario and the team)
- **Date:** 2026-12-14
- **Deciders:** Demir Cücü (project manager); edge, backend and dashboard changes and the DRAFT
  contract change authorised by him for this task
- **Builds on:** [ADR 0006](0006-live-camera-observability.md) (camera data is observability
  only). Nothing in this ADR weakens it.

## Context

Until now one IZUM camera (`tekel-meydani`) ran end to end. The IZUM list has 101 cameras, about
71 distinct streams, of which about 40 gave pictures in the 2026-12-11 probe. The municipal
camera server is fragile:

- with **4 concurrent streams it dropped every stream** (about 5 times in 6 minutes);
- a **single stream is closed after about 2–3 minutes** (session rotation, normal);
- one connection at a time held for 8 minutes without a drop.

The team wants every usable camera on the dashboard map and in the local preview, and wants to
know where the pilot could grow. It must not cost the municipality anything, and it must not
change what ADR 0006 decided.

## Decision

1. **One global connection budget**, `gate.max_connections` (default **1**), shared by every
   camera, stream or snapshot. A counting semaphore in `ServerGate` enforces it, including
   reconnects and failures; tests prove the fake server never sees more connections than the
   budget.
2. **Most cameras are snapshot cameras.** A visit connects, takes a short burst (3 pictures,
   1 s apart, at most 3 s), disconnects and waits for its next turn. Only `fleet.persistent_ids`
   (default `tekel-meydani` only) are streams. With budget 1 the stream shares the slot: it holds
   it 120 s (inside the server's 2–3 min session), then yields it 120 s to the snapshot rotation.
3. **Fair, priority-weighted rotation.** Stride scheduling with tier weights 3 / 2 / 1:
   tier 1 = pilot cameras (mapping) and the pilot-candidate cameras, tier 2 = within 400 m of a
   signalised junction (OpenStreetMap), tier 3 = the rest. No camera is visited more often than
   **every 60 s**. Cameras that gave no picture in the probe are on probation (low weight, a
   failure waits a day); cameras with `channel_disabled` are asked again once a day.
   `configs/fleet_plan.yaml` (generated, committed) records mode, tier and planned interval per
   camera: today about 9 min for tier 1, 13 min for tier 2 and 26 min for tier 3 at budget 1.
4. **The guards stay and grow.** Mandatory backoff; session rotation (a close after ≥ 60 s with
   pictures) is not a failure; HTTP 403/429 stop asking that camera, 429 on three cameras stops
   everything; server-type failures on 2 cameras or twice on one camera within 5 minutes stop
   all connections. New for the fleet: when a snapshot camera fails, the reference camera
   (`tekel-meydani`) is checked right away; if it works, the failure is the camera's own and
   does not count towards the stop rule (but 6 such failures in 5 minutes stop everything,
   `fleet.camera_fault_limit`). After any counted drop every worker pauses 60–90 s.
5. **Kill switch.** The flag file `data/raw/edge_telemetry/KILL` (`fleet-kill`), or `SIGUSR1`,
   closes every connection within 2 s (polled every 0.5 s; tested). A new run refuses to start
   while the flag exists.
6. **Raising the budget needs proof.** `probe ramp` starts at 1 connection and adds one after N
   clean minutes, up to a hard ceiling of 3; it stops at the first drop that is not a normal
   session rotation, and recommends **the highest clean level minus one**. It never changes the
   configuration by itself: the fleet refuses a budget above 1 unless the newest
   `reports/probe/ramp_<date>.json` recommends at least that much, and never above 3. Live
   tests run only between 09:00 and 17:00 Istanbul time, at most 15 minutes each.
7. **Contract (DRAFT, still v0.2.0).** Optional `sampling` {`mode`, `expected_interval_s`,
   `burst_frames`} on both camera messages, an optional whole-picture `stopped`; lane `stopped`
   and `queue_m` may be `null` (not estimable, e.g. one picture), never 0. The camera registry
   lists every enabled camera with a position, with its sampling mode, interval and
   `priority_tier`. Additive, except the `null` widening, which the backend and dashboard handle
   in the same change.
8. **Freshness is per camera.** The backend flags a camera STALE after
   max(`CAMERA_STALE_AFTER_S`, `CAMERA_STALE_K` (2.5) × its expected interval). The dashboard
   uses the same limit (`stale_after_s`).
9. **No flood.** At most one camera event per camera and second (unchanged); the 1 s tick sends
   one `camera_batch` when several cameras changed; 5 or more up/down transitions in one tick
   become one aggregated log event per direction. `CAMERA_MAX_TRACKED` rises to 150.
10. **One detector, bounded.** All pictures go through one batched YOLO in one thread, through
    a bounded queue; pictures older than `max_frame_age_s` are dropped. Cameras without lanes
    publish whole-picture counts with `lanes: []`.
11. **Privacy unchanged.** No pictures, thumbnails or stream URLs leave the edge machine:
    pictures stay in memory (and in gitignored folders when the recorder or `fleet-snapshots`
    runs), the preview binds to 127.0.0.1, URLs stay in `configs/cameras.local.yaml`. CI and
    the tests never contact the municipal server (a local fake MJPEG server serves 65 cameras).

## Consequences

- Every usable camera appears on the map and in the preview, refreshed every few minutes. The
  numbers of snapshot cameras are coarse (one burst per visit): good for "is traffic there",
  not for queues over time.
- The municipal server sees at most one connection from us (more only after a clean ramp test).
- Pilot expansion has data to start from ([reports/pilot_candidates](../../edge/reports/pilot_candidates/README.md)).
- Consumers of `camera_observation` must handle `null` in lane `stopped`/`queue_m`.

## Alternatives considered

- **Several parallel streams:** fast refresh, but exactly what made the server drop everything.
- **A third-party map clustering library:** another dependency for ~70 markers; a 50-line grid
  clustering in `dashboard/src/lib/fleet.ts` is enough and tested.
- **Contract v0.3:** cleaner versioning, but all three consumers change in this PR anyway and
  the additions are optional; the only widening (`null`) is documented. To revisit before the
  contracts leave DRAFT.

## Open points

- The ramp test and the first live fleet runs are still to be done (window 09:00–17:00).
- İzBB has not confirmed the stream licence (ADR 0006): the fleet stays local and read-only.
- Views of the candidate cameras are not verified (`configs/camera_review.yaml`).
