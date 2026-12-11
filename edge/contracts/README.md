# Edge-only message schemas (DRAFT)

**Status: DRAFT, edge-internal.** Not part of `shared/contracts/` until Ario (backend) and Nihat (edge) approve.

| Schema | Topic (after `izmir/corridor/v1`) | QoS | Retained |
|---|---|---|---|
| [`camera_observation`](camera_observation.schema.json) | `edge/cameras/{camera_id}/observation` | 0 | no |
| [`camera_health`](camera_health.schema.json) | `edge/cameras/{camera_id}/health` | 1 | yes |

- The header copies the v0.2 envelope (`message_id`, `type`, `source`, `timestamp`, `correlation_id`, `payload`), but `schema_version` is `0.1.0-draft`.
- `payload.source` is `live_izum`: pictures from the public IZUM cameras, not from our own edge devices.
- These messages never go to `edge/{intersection_id}/queue`. A v0.2 `queue_telemetry` for a camera needs ROI lanes (M4) and a mapping Demir has confirmed.
- `counts_by_class`: `null` means the model cannot detect that class (ambulance, fire_truck with COCO weights). It never means zero.
- The broker ACL (`backend/mqtt/acl.template`) lets `edge` write and `backend` read both topics. DRAFT: Ario reviews this in the PR.
