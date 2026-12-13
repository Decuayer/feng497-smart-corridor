# Interfaces between modules

Human-readable summary of [`shared/contracts/`](../shared/contracts/). **All interfaces are DRAFT v0.2.0.** The JSON Schemas are the source of truth; this page explains them.

## Lights and ids

[`intersections.yaml`](../shared/contracts/intersections.yaml) lists 24 lights. The ids are used in every message and topic.

| Class | Count | Actuation | Meaning |
|---|---|---|---|
| `pilot` | 6 | `hil` | `alsancak_station`, `lozan`, `montro`, `basmane`, `cankaya`, `konak_pier`: KPI points, with an ESP32 controller on the bench |
| `corridor` | 6 | `sim_only` | Other lights on an emergency-corridor route |
| `network` | 12 | `sim_only` | The remaining lights of `osm_alsancak_v1` |

Who talks to whom, as diagrams: [architecture](architecture/README.md#3-software-as-built). Why: [decisions](decisions/).

## Message flows

Topics are relative to the prefix `izmir/corridor/v1`. Full list: [`mqtt_topics.md`](../shared/contracts/mqtt_topics.md).

| Message | Path | Topic |
|---|---|---|
| `queue_telemetry` | edge → backend, ai | `edge/{id}/queue` |
| `device_status` | every device and service → backend | `edge/{id}/status`, `control/{id}/status`, `v2i/status`, `ai/status`, `backend/status` |
| `v2i_emergency_raw` | V2I gateway → backend | `v2i/emergency/raw` |
| `emergency_request` | backend (after verification) → ai | `emergency/request` |
| `signal_command` | ai → backend (validates) → ESP32 | `ai/{id}/signal_command` → `control/{id}/signal_command` |
| `controller_state` | ESP32 → backend, ai | `control/{id}/state` |
| `system_log_event` | all → backend log store, ai (briefing) | `logs/{component}` |
| `operator_briefing` | ai → backend → dashboard | `ai/briefing` |
| `camera_observation`, `camera_health` (DRAFT) | edge (public IZUM cameras) → backend → dashboard. **Observability only:** never to ai or control | `edge/cameras/{camera_id}/observation`, `.../health` |

## Key semantics

- **Envelope.** Every message has `message_id`, `schema_version`, `type`, `source`, `timestamp` (real UTC), `correlation_id` and `payload`. Simulated messages also set `synthetic: true` and `sim_time_s`.
- **Tracing.** `correlation_id` is the `request_id` of the emergency trip on every message the trip causes: raw frame, verified request, signal commands, controller states and log events. A message that starts no chain uses its own `message_id`.
- **Queue telemetry** reports per-lane `queue_vehicles`, `queue_length_m`, `stopped_vehicles` (speed < 0.1 m/s), `occupancy` in [0, 1] and optional counts per class.
- **Emergency request**: one `request_id` per trip, `request_type` request → update... → cancel. `route_intersection_ids` lists the upcoming lights, nearest first.
- **Signal command** is a *request* for the next green phase. The schema enforces `green_duration_s` in [10, 60], `yellow_s = 3` and `all_red_s = 1`. A command names one phase of the phase plan, so it cannot ask for conflicting greens. `sequence` increases per light within one `session_id`. The hardware interlock and watchdog stay authoritative.
- **Controller state** is what the controller really shows, including the result of the last command.
- **System log event** is a structured event with `component`, `severity`, `event_type`, a short `message` and `data`. The LLM summariser may only reference facts that appear in these events.

## Open decisions for teammates

These are defaults that Demir chose so that the integration could continue. Each one is **DRAFT** until its owner confirms or changes it.

### Tolga Uçar (hardware)

| Topic | DRAFT default | Where |
|---|---|---|
| Raw V2I frame | JSON frame, Base64, HMAC-SHA256 over the exact frame bytes. One key per vehicle, `key_id = vehicle_id`. Replay protection: `issued_at` window plus a strictly increasing `counter`. A compact binary frame for LoRa may replace the JSON | `v2i_emergency_raw`, `v2i_frame` |
| Controller feedback | Mode, stage, current phase, result of the last command, interlock and watchdog flags. On every change and at least every 5 s, retained | `controller_state` |
| `phase_id` format | `P1`...`Pn` from the phase-plan registry. The relay-channel mapping per phase is still missing | `registry/phase_plans.json` |
| Extra lights | The 18 lights beyond the pilots are `sim_only`: they have no controller and never receive `control/...` messages | `intersections.yaml` |
| Controller heartbeat | `control/{id}/status`, same schema as the edge heartbeat | `device_status` |
| Conflict matrix | Two lanes may be green together only if some phase of the plan does it. A real matrix per intersection replaces this | `integration/testbench/contracts.py` |
| End of a command | The controller keeps a green up to 5 s longer than requested (never beyond 60 s), then runs its local plan. `valid_for_ms` limits how long a command may wait for the minimum green | `integration/testbench/controller.py` |
| After a fault | Watchdog: flashing yellow, then all-red and the local plan. Interlock: locked out until somebody resets the board | `integration/testbench/controller.py` |

### Nihat Efe Kargı (edge)

| Topic | DRAFT default | Where |
|---|---|---|
| Heartbeat | JSON, every 10 s, retained. One edge device per intersection with its own MQTT connection and one last will | `device_status` |
| Telemetry rate | 1 Hz, one message per intersection with all its lanes | `queue_telemetry` |
| Camera lanes | `{approach}_{n}`: approach = compass side the traffic comes from, n = 1 at the kerb. Mapped to SUMO lanes from the network geometry; needs a check against the real camera views | `registry/lane_map.json` |

### Öykü Doğa Dabak (simulation)

| Topic | DRAFT default | Where |
|---|---|---|
| Pilot mapping | The six junctions of `osm_alsancak_v1`. Alsancak Station = Şair Eşref × Talatpaşa, Basmane = 9 Eylül Meydanı, Konak Pier = Gazi × Cumhuriyet | `intersections.yaml` |
| Ids of the extra lights | Street names (`sair_esref_x_hurriyet`), stable when the network is rebuilt; `tls_id` per fixture | `intersections.yaml` |
| Phase plans | The synthesized plans of `osm_alsancak_v1`, not the municipality's timings | `registry/phase_plans.json` |
| `sumo_tls_id` | Still TBD: ids in the real `simulation/` network | `intersections.yaml` |
| Corridor order | Still TBD: order of the 3 km KPI corridor | `intersections.yaml` |
