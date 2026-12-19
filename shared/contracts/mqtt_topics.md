# MQTT topics (DRAFT v0.2.0)

> **Status: DRAFT.** Owner of the broker and topic tree: **Ario Bashiri** (`backend/`).
> Proposed by Demir Cücü while integrating the modules; Ario can still change it.
> All changes go through a PR reviewed by the producer and consumer owners.

Broker: Eclipse Mosquitto. Every payload is UTF-8 JSON: an [`envelope`](schemas/v0.2/envelope.schema.json) whose `payload` validates against the schema named by its `type`.
Broker host, port and credentials come from environment variables (`MQTT_*` in `.env.example`); they are never committed.

Topic prefix: `izmir/corridor/v1` (`MQTT_TOPIC_PREFIX`). The `v1` is the major version of the **topic tree**; the message version is `schema_version` in the envelope. `{intersection_id}` is an `id` from [`intersections.yaml`](intersections.yaml), pilots and network lights alike.

| Topic (after the prefix) | Payload (`type`) | Producer → consumer | QoS | Retained |
|---|---|---|---|---|
| `edge/{intersection_id}/queue` | [`queue_telemetry`](schemas/v0.2/queue_telemetry.schema.json), 1 Hz | edge (Nihat) → backend, ai | 0 | no |
| `edge/{intersection_id}/status` | [`device_status`](schemas/v0.2/device_status.schema.json) | edge (Nihat) → backend | 1 | yes, last will |
| `edge/cameras/{camera_id}/observation` | **DRAFT** [`camera_observation`](schemas/v0.2/camera_observation.schema.json), public IZUM cameras: about 2 Hz for a stream camera, one per visit (every few minutes) for a snapshot camera, see `sampling`. Observability only | edge (Nihat), bench simulator → backend only | 0 | no |
| `edge/cameras/{camera_id}/health` | **DRAFT** [`camera_health`](schemas/v0.2/camera_health.schema.json), on every state change. Observability only | edge (Nihat), bench simulator → backend only | 1 | yes |
| `v2i/emergency/raw` | [`v2i_emergency_raw`](schemas/v0.2/v2i_emergency_raw.schema.json), signed | V2I gateway (Tolga) → backend | 1 | no |
| `v2i/status` | [`device_status`](schemas/v0.2/device_status.schema.json) | V2I gateway (Tolga) → backend | 1 | yes, last will |
| `emergency/request` | [`emergency_request`](schemas/v0.2/emergency_request.schema.json) | **backend only** → ai | 1 | no |
| `ai/{intersection_id}/signal_command` | [`signal_command`](schemas/v0.2/signal_command.schema.json) | ai (Demir) → backend | 1 | no |
| `ai/status` | [`device_status`](schemas/v0.2/device_status.schema.json); the ai-bridge adds the DRAFT `runtime` block (controller, scenario, demand source, speed, answer to the last `ai/control` command) | ai (Demir) → backend | 1 | yes, last will |
| `ai/control` | **DRAFT** [`ai_control`](schemas/v0.2/ai_control.schema.json): set_controller (with guard and gate), set_scenario, set_speed, set_demand, inject_incident, clear_incident, dispatch_emergency, set_shadow, reset, from an admin or operator via the REST API ([ADR 0009](../../docs/decisions/0009-runtime-control.md)). Acts on the simulation; a controller switch waits for a phase boundary and passes the PhaseMachine | backend → ai | 1 | no |
| `ai/metrics` | **DRAFT** [`sim_metrics`](schemas/v0.2/sim_metrics.schema.json), 1 Hz: what the running twin and its control measure ([ADR 0011](../../docs/decisions/0011-live-control-and-shadow-baseline.md)). Simulation output, display only | ai (Demir) → backend | 0 | no |
| `ai/briefing` | [`operator_briefing`](schemas/v0.2/operator_briefing.schema.json) | ai (Demir) → backend | 1 | yes |
| `control/{intersection_id}/signal_command` | [`signal_command`](schemas/v0.2/signal_command.schema.json) | **backend only** → ESP32 (Tolga) | 1 | no |
| `control/{intersection_id}/state` | [`controller_state`](schemas/v0.2/controller_state.schema.json) | ESP32 (Tolga) → backend, ai | 1 | yes |
| `control/{intersection_id}/status` | [`device_status`](schemas/v0.2/device_status.schema.json) | ESP32 (Tolga) → backend | 1 | yes, last will |
| `logs/{component}` | [`system_log_event`](schemas/v0.2/system_log_event.schema.json) | all modules → backend log store, ai (briefing) | 1 | no |
| `backend/status` | [`device_status`](schemas/v0.2/device_status.schema.json) | backend → ai, ESP32 | 1 | yes, last will |

## Rules

- The backend is the only component that talks to both the AI and the hardware. The AI never publishes to `control/...`; the broker ACL enforces it.
- Only the backend publishes `emergency/request`, after it has verified the HMAC signature, the age and the counter of the raw frame.
- The backend validates every signal command (schema, registry, phase plan, sequence, minimum and maximum green) and forwards it only for lights with `actuation: hil`. Commands for `sim_only` lights are logged and shown, never forwarded.
- Commands are **never retained**: a controller that reconnects must not execute an old one.
- Signal commands are *requests*. The hardware interlock (< 35 ms) and the 1000 ms watchdog (flashing-yellow fallback) are authoritative.
- If the central link fails, controllers fall back to local adaptive Webster mode (`controller_state.mode = local_webster`).
- One device = one MQTT connection = one last will (`device_status` with `status: offline`, `reason: last_will`). The timestamp of a last will is the connect time, so receivers use their own arrival time.
- QoS 1 can deliver twice: receivers drop a `message_id` they have already seen.
- Production brokers must use TLS and per-client credentials with topic ACLs.
- **Camera topics are observability only (DRAFT).** `edge/cameras/...` is never an input to `ai/`, `control/...`, the emergency logic or the KPIs, and camera data is never republished to `edge/{intersection_id}/queue`. Only the backend reads it, to show it. `{camera_id}` must equal `payload.camera_id`. `payload.source` is `synthetic` exactly when the envelope has `synthetic: true`. In `counts_by_class`, `null` means "cannot be detected", never 0. `stopped` (whole picture and per lane) and `queue_m` are `null` when they cannot be estimated (one picture only, or the previous one too old), never 0. The optional `sampling` block (`mode` stream/snapshot, `expected_interval_s`, DRAFT, added to v0.2.0 without a version bump) tells the backend how often to expect the camera; a missing block means a stream at about 2 Hz. The optional `flow` block (DRAFT) carries the vehicles that passed each lane's count line in the last completed 1- or 5-minute bin; it may calibrate only the twin's simulated demand ([ADR 0008](../../docs/decisions/0008-camera-flows-calibrate-twin-demand.md)). The known cameras are in [`registry/cameras.json`](registry/cameras.json). See [ADR 0006](../../docs/decisions/0006-live-camera-observability.md) and [ADR 0007](../../docs/decisions/0007-camera-fleet.md) (camera fleet).

## Moving from v0.1

v0.1 messages have no envelope (files directly in [`schemas/`](schemas/)). They stay valid for the AI's offline files (JSONL recordings and reports). On MQTT, v0.2 replaces them:

| v0.1 | v0.2 |
|---|---|
| `schema_version`, `message_id` / `event_id`, `timestamp` in each message | in the envelope; `command_id` and `request_id` stay in the payload |
| `source_id` (telemetry) | `envelope.source` |
| `source` (log event) | `component` |
| `source` (emergency request) | `channel` |
| `sim.sim_time_s`, `sim_time_s`, `synthetic` | in the envelope |
| simulation time used as `timestamp` | always real UTC; simulation time only in `sim_time_s` |
| `route.intersection_ids` | `route_intersection_ids` |
| `approach: "north"` (free text) | 8 compass sides, `_2` for a second arm |
| `phase_id: "0"` (index) | `P1`, `P2`, ... from [`registry/phase_plans.json`](registry/phase_plans.json) |
| `intersection_id` limited to six values | any id in the registry |
