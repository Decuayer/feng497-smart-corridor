# ADR 0006: Live IZUM camera data is observability only

- **Status:** Proposed (in use; to be reviewed by Ario, Nihat and the team)
- **Date:** 2026-12-14
- **Deciders:** Demir Cücü (project manager); backend and dashboard changes authorised by him in Ario's modules

## Context

`edge/` (`corridor_edge`) analyses the public IZUM traffic-camera streams: vehicle counts per class, lanes from a drawn ROI, and a queue estimate. The numbers are useful to compare the digital twin with the street. But they are not ready to steer signals:

- The mapping of a camera to a light, and of its lanes to SUMO lanes, is checked by hand for one camera only (`tekel-meydani` → Alsancak Station).
- There is no homography yet: a queue is "stopped vehicles × 7.5 m", an estimate.
- The COCO weights cannot tell an ambulance or a fire truck from other vehicles.
- The streams belong to İzBB. They can stop, freeze or back off at any time, and we may use only one at a time until İzBB answers.
- The project validates control **only** in simulation and hardware-in-the-loop. Its signals are driven by the SUMO twin, not by the street the camera sees.

## Decision

1. **Own topics, own store.** Cameras publish DRAFT v0.2 `camera_observation` (QoS 0) and `camera_health` (QoS 1, retained) on `edge/cameras/{camera_id}/...`. The backend keeps them in `CameraStore` (`backend/app/cameras.py`), apart from the intersection state. Nothing is republished to `edge/{intersection_id}/queue`.
2. **Read-only.** Camera data never reaches the AI, the command gateway, `control/...`, the emergency logic or the KPI tiles. Camera rejects are counted under `/metrics` → `cameras` only, never in the intersection counters. A camera outage logs `sensor_offline` without an `intersection_id`, so no light is reported as losing data.
3. **Provenance is explicit.** Payload `source` (`live_izum` or `synthetic`) must agree with the envelope's `synthetic` flag, or the message is rejected. The dashboard always shows `LIVE · IZUM camera` or `SYNTHETIC`. It shows camera values next to simulated ones in two labelled columns, never merged or averaged.
   *Amended 2026-12-24 (DRAFT):* a third source, `recorded_izum`, replays the numbers of an earlier real session. It must carry the original time in `recorded_at`, is labelled `RECORDED · IZUM camera` with that time, and sends no `flow` block, so it cannot change the simulated demand.
4. **Null is not zero.** A class the model cannot detect is `null` in the contract, the API and the WebSocket. The dashboard shows "n/a – not detectable", never 0.
5. **Stale is derived, not reported.** A camera is STALE after `CAMERA_STALE_AFTER_S` without an observation, whatever its last (retained) health message says. Values of a camera that is not ONLINE or DEGRADED, or is stale, are shown only as "last known · <age> old", in muted text, and never as comparable with the current simulation.
6. **The topic is the authority.** A topic id that differs from the payload, invalid JSON, a schema violation or a provenance mismatch is counted by reason, logged without content and dropped.
7. **Bounded and numbers only.** Lanes ≤ 32, boxes ≤ 300, history 600 samples per lane at 1 Hz, `CAMERA_MAX_TRACKED` cameras, `CAMERA_WS_MAX_HZ` events per camera. No images and no stream URLs anywhere outside the edge's gitignored `cameras.local.yaml`.
8. **Tested end to end.** A synthetic `fake-camera` service (compose profiles `demo` and `bench`) uses the real broker and ACL. `integration/e2e/test_cameras.py` checks the path to REST and WebSocket, the outage (one `sensor_offline`) and the isolation of intersection, signal and emergency state.

## Alternatives considered

- **Publishing camera queues as `queue_telemetry` on `edge/{intersection_id}/queue`:** the AI and the KPIs would use them at once, mixed with the twin's data. That is exactly what must not happen yet.
- **One store with a source flag:** less code, but every consumer of the intersection state would have to filter it, and one missed filter would mix live data into control.
- **Showing the latest values without a stale rule:** a frozen stream would look like a quiet street.

## What is required before live camera data could ever influence control

None of this is planned for the capstone. It is listed so that the step is never taken by accident:

1. **Mapping:** every camera, lane and approach mapped to SUMO lanes and verified by two people, with the review in `edge/configs/camera_review.yaml`.
2. **Measurement:** a homography per camera and queue lengths in metres, calibrated against ground truth (manual counts or a second sensor) with a stated error. No "× 7.5 m" estimates.
3. **Detection:** weights that detect emergency vehicles, validated on Izmir footage, or the classes stay `null` and play no part.
4. **Availability:** an agreed availability target per camera, with a defined fallback (local Webster mode) when it is missed. Stale or frozen data must switch the fallback on, not hold a decision.
5. **Rights:** written permission from İzBB for continuous use of the streams, and a privacy review (plates and faces).
6. **Trust:** authenticated edge devices (per-device accounts or signed messages), TLS on the broker, and a contract that is no longer DRAFT, approved by Nihat, Ario and Demir.
7. **Validation:** the AI trained and tested with the camera's error model in SUMO, then hardware-in-the-loop with Tolga's interlock and watchdog. Never on live municipal controllers.
8. **A new ADR** that replaces this one, approved by every affected owner.

## Consequences

- The dashboard can compare the twin with the street now, without any risk to control.
- Camera problems (outages, rejects, stale data) stay visible on the dashboard and in the camera metrics, and never disturb the intersection metrics.
- Edge builds with the old `0.1.0-draft` schema are rejected by the backend; the edge must publish `schema_version: 0.2.0`.
- To use camera data for control, the steps above and a new decision are needed.
