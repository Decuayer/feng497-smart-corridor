# backend/: Distributed backend and BPR routing service

- **Owner:** Ario Bashiri (CE)
- **Status:** in progress (MQTT ingest, V2I verification, signal-command gateway, logs, REST/WebSocket API, login, BPR routing, demo mode). Not yet done: persistent storage.

## Purpose

The integration hub of the system. It runs the MQTT broker (Eclipse Mosquitto) and FastAPI services (REST + WebSocket). It verifies emergency requests, forwards telemetry and commands between modules, stores system logs, and serves the dashboard and the mobile app. It also hosts the BPR link-delay dynamic routing service.

## Scope

**Belongs here:** FastAPI app; MQTT client/bridge; Mosquitto configuration (with no credentials committed); HMAC/AES verification of V2I requests on the server side, in agreement with Tolga; forwarding of `signal_command` messages to the ESP32 controllers; the log store; the REST/WebSocket API for the dashboard and the mobile app; the BPR routing service; the fallback-to-Webster trigger when the central link fails.

**Does not belong here:** signal-control decisions (`ai/`), firmware (`hardware/`), the dashboard UI (`dashboard/`), the analytical BPR/DTA formulation (`analysis/`).

## Sub-structure

```
backend/
├── app/          # FastAPI app: main (REST + WebSocket), hub (MQTT messages), gateway, v2i, logstore, auth, state, demo
├── mqtt/         # consumer.py (broker connection), mosquitto.conf, acl.template
├── routing/      # bpr.py: BPR link delay + incremental assignment
├── simulator/    # fake_edge.py: contract-shaped fake edge devices (dev/demo only)
├── tests/        # pytest, no SUMO needed (includes schema checks against shared/contracts)
├── docker-compose.yml, Dockerfile
└── requirements.txt, requirements-dev.txt, requirements.lock (exact versions for the image)
```

## Interfaces

- **Consumes:** [`queue_telemetry`](../shared/contracts/schemas/queue_telemetry.schema.json), raw V2I frames, [`signal_command`](../shared/contracts/schemas/signal_command.schema.json) from `ai/`, [`system_log_event`](../shared/contracts/schemas/system_log_event.schema.json) from every module.
- **Produces:** verified [`emergency_request`](../shared/contracts/schemas/emergency_request.schema.json), `signal_command` to the ESP32 controllers, REST/WebSocket APIs, the log store.
- Topic tree: [`shared/contracts/mqtt_topics.md`](../shared/contracts/mqtt_topics.md). **Owner: Ario.** Please confirm or change the drafts.

## Implemented so far

- **Subscribes** (prefix from `MQTT_TOPIC_PREFIX`, default `izmir/corridor/v1`): `edge/+/queue`, `edge/cameras/+/observation` and `.../health` (see below), every `.../status`, `v2i/emergency/raw`, `ai/+/signal_command`, `control/+/state` and `logs/+`. Messages are [v0.2](../shared/contracts/mqtt_topics.md): envelope + payload, validated in strict mode with the generated models in `app/contracts/` and checked against the light registry. Invalid messages are counted, logged without their content and dropped; repeated `message_id`s are dropped.
- **Aggregation (ASSUMPTION):** lanes of one approach are combined for the dashboard: longest lane queue, mean occupancy, summed counts. Approaches are labelled `N`, `NE`, ..., `E2` for a second arm. Queue KPIs use the six pilots only.
- **V2I verification** (`app/v2i.py`): a raw frame becomes an `emergency_request` only if its HMAC-SHA256 matches the vehicle's key (`V2I_KEYS`), it is fresh (`V2I_MAX_AGE_S`) and its counter increases. A trip without updates for 30 s is cancelled, so no green is held for a lost vehicle.
- **Command gateway** (`app/gateway.py`): the only way from `ai/...` to `control/...`. It rejects green outside 10-60 s, yellow other than 3 s, all-red other than 1 s, unknown phases, a change before 10 s of green, extensions beyond 60 s, old or out-of-order commands, and preemption without a verified request. Commands for `sim_only` lights are shown but not forwarded. Nothing is queued while the broker is down.
- **Logs:** events of all modules plus the backend's own (also published on `logs/backend`), with every gateway decision. One `correlation_id` follows an emergency from the frame to the controller.
- **REST** under `/api/v1` (interactive docs at `/docs`). All need a login except `/auth/login`: `/registry` (all lights), `/intersections`, `/intersections/{id}`, `/intersections/{id}/history`, `/emergencies`, `/signals`, `/devices`, `/commands`, `/briefings`, `/logs` (filters: `intersection_id`, `correlation_id`, ...), `/metrics`, `/links` (`PUT` needs admin), `POST /route/recommend` (operator). **WebSocket** `/api/v1/ws?ticket=...` with one-time tickets from `POST /auth/ws-ticket`. The same paths without `/api/v1` still work but are deprecated.
- **Operations** (no login): `/health` (process alive), `/ready` (503 until the broker is connected), `/prometheus` (metrics).
- **Auth:** JWT (HS256), roles `viewer` < `operator` < `admin`, login rate limiting, `POST /auth/logout` revokes the token. It **fails closed**: outside demo mode the backend refuses to start without `AUTH_USERS` and a `JWT_SECRET` of 32+ characters, or with `AUTH_ENABLED=false`. The public demo users (`admin` / `operator`) exist only with `DEMO_MODE=true`.
- **Firebase sign-in (optional, mobile app):** `POST /api/v1/auth/firebase` exchanges a Firebase ID token for the normal backend token (same roles, WebSocket tickets and logout). It is off unless `FIREBASE_PROJECT_ID` is set. Access is an allowlist in `FIREBASE_USERS` (`email:role;...`): the Firebase account must have a **verified** email and be listed, so a public Firebase sign-up grants nothing. The token is checked against Google's public keys (RS256, audience and issuer = the project); `pyjwt[crypto]` needs the `cryptography` package, already in `requirements.lock`.
- **Demo mode:** `DEMO_MODE=true MQTT_ENABLED=false` generates contract-shaped data for all six intersections, a moving ambulance and a SYNTHETIC camera fleet (every registry camera in its sampling mode: `tekel-meydani` as a stream, the others as snapshots every `DEMO_SNAPSHOT_INTERVAL_S` (30) s; `DEMO_CAMERA_FLEET=N` limits it to the N most important; about one snapshot camera in ten stays OFFLINE), with no broker. The fleet goes STALE and then OFFLINE for 60 s every 5 minutes; `DEMO_CAMERA_OUTAGES=false` keeps it ONLINE for presentations.

### Live IZUM cameras (DRAFT, observability only)

The edge's `camera_observation` and `camera_health` messages ([v0.2 schemas](../shared/contracts/schemas/v0.2/)) go to their own store (`app/cameras.py`), apart from the intersection state. **They never reach the AI, the command gateway, `control/...`, the emergency logic or the KPIs**, and nothing is republished to `edge/{intersection_id}/queue`. Decision record: [ADR 0006](../docs/decisions/0006-live-camera-observability.md).

- **Subscribes:** `edge/cameras/+/observation` (QoS 0) and `edge/cameras/+/health` (QoS 1, retained). The topic is the authority: a `camera_id` that differs from the topic, a `source` that disagrees with the envelope's `synthetic`, invalid JSON or a schema violation (including another `schema_version` than `0.2.0`) is counted, logged without content and dropped. These rejects count only under `/metrics` → `cameras`, never in the intersection counters.
- **Cameras:** the ones in [`registry/cameras.json`](../shared/contracts/registry/cameras.json) (mapping to a light, ROI lanes with `lane_map` ids), plus unregistered ids up to `CAMERA_MAX_TRACKED`.
- **Health:** a camera is STALE after max(`CAMERA_STALE_AFTER_S`, `CAMERA_STALE_K` × its expected interval) without an observation, whatever its last health message says. The expected interval comes from the message's `sampling` block, else the registry (snapshot cameras of the edge fleet: minutes; [ADR 0007](../docs/decisions/0007-camera-fleet.md)), else a 2 Hz stream. One `sensor_offline` log event when it goes down (OFFLINE, FROZEN, BACKOFF or stale) and one `sensor_online` when it comes back, with one `correlation_id` per outage, `detector_id = izum-camera:<id>` and **no** `intersection_id`: no light loses data. Transitions are logged at the next 1 s tick; `CAMERA_LOG_AGGREGATE` (5) or more in one tick become one aggregated event per direction (`data.aggregated`, `camera_ids`, `outages`).
- **History:** per lane, one sample per second (newest of the second), at most `CAMERA_HISTORY_LEN` (600 = 10 min).
- **Null is not zero:** class counts the model cannot detect (`ambulance`, `fire_truck` with COCO weights) stay `null` in REST and WebSocket.
- **REST** (login needed): `GET /cameras` (list with mapping, provenance label, state, stale flag, `stale_after_s`, `sampling`, `priority_tier`, `has_roi`, fps, availability, latest lanes; optional filters `state=ONLINE,STALE,UNKNOWN`, `mode=stream|snapshot`, `mapped=true|false`, `intersection=<id>`, `has_roi=true|false`; without filters the list is unchanged), `GET /cameras/{id}` (also the latest boxes as `cls`, `conf`, `xyxy`; numbers only), `GET /cameras/{id}/history?lane=<lane id or index>&limit=600`. 404 for an unknown camera or lane.
- **WebSocket:** `camera` (the summary, without boxes; at most `CAMERA_WS_MAX_HZ` per camera, newer data is coalesced) and `camera_health` (when the state or the stale flag changes). When the 1 s tick has news for several cameras it sends one `camera_batch` (`{cameras: [...], health: [...]}`) instead; still at most one camera event per camera and second. The snapshot on connect has `cameras`. Lane `stopped`/`queue_m` and history points may be `null` (not estimable, never 0).
- **Metrics:** `/metrics` → `cameras` (`registered`, `tracked`, `online`, `stale`, `messages_received`, `messages_rejected`, `rejected_by_reason`, `max_observation_age_s`); `/prometheus` → `corridor_camera_*` and `corridor_cameras_*`.
- **Config** (root [`.env.example`](../.env.example), also in `docker-compose.yml`): `CAMERA_STALE_AFTER_S=10`, `CAMERA_STALE_K=2.5`, `CAMERA_HISTORY_LEN=600`, `CAMERA_MAX_TRACKED=150`, `CAMERA_WS_MAX_HZ=1`, `CAMERA_LOG_AGGREGATE=5`; `DEMO_CAMERA_OUTAGES=true`, `DEMO_CAMERA_FLEET=0`, `DEMO_SNAPSHOT_INTERVAL_S=30` (demo mode only).
- **Fake camera:** [`simulator/fake_camera.py`](simulator/fake_camera.py) publishes SYNTHETIC observations for the registry cameras with the `simulator` account (service `camera-simulator` in profile `sim` here, `fake-camera` in the root profiles `demo` and `bench`). Every camera runs in its registry sampling mode: streams at `--rate` with their own connection and last will, snapshot cameras every `--snapshot-every` (30) s over one shared connection; `--fleet N` takes the N most important, `--cameras` names them. It has a 15 s outage every 120 s; `docker stop` sends a clean OFFLINE.
- **Images and URLs:** none. Only numbers and box coordinates reach the backend; stream URLs stay in the edge's gitignored `cameras.local.yaml`.

## Setup, run, test

Configuration comes from environment variables; the keys are in the root [`.env.example`](../.env.example).

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

# Demo (no broker): API on http://localhost:8000
DEMO_MODE=true MQTT_ENABLED=false uvicorn app.main:app --port 8000
# PowerShell:  $env:DEMO_MODE="true"; $env:MQTT_ENABLED="false"; uvicorn app.main:app --port 8000

# After a change of requirements.txt: update the exact versions used in the Docker image
uv pip compile requirements.txt --python-version 3.12 --python-platform linux --generate-hashes -o requirements.lock

# Tests and lint
python -m pytest tests -m "not sumo" -q
ruff check . && black --check .
```

With Docker (broker + backend, optional fake edge devices):

```bash
python scripts/init_env.py                 # once, from the repo root: random secrets in .env
cd backend
docker compose --env-file ../.env up --build                  # mosquitto + backend
docker compose --env-file ../.env --profile sim up --build    # also the fake edge devices
```

The generated dashboard logins are in `AUTH_USERS` in `.env`. Without `--env-file ../.env` Compose stops with a "missing" message instead of starting with weak defaults.

### Broker security

- No anonymous access. Each client has its own account (`backend`, `ai`, `edge`, `v2i`, `controller`, `simulator`); one with an empty password is not created. [`mqtt/acl.template`](mqtt/acl.template) lists what each may read and write. `edge` and `simulator` (the fake camera) may write the two camera topics; only `backend` reads them. Only `backend` can publish to `control/...`.
- A denied **publish** is dropped silently at QoS 0 and 1 for MQTT 3.1.1 clients. If messages go missing, check the ACL first.
- Ports are published on `127.0.0.1` only. `BIND_ADDR` opens them for an isolated hardware bench.
- TLS: put `ca.crt`, `server.crt` (DNS name `mosquitto`) and `server.key` in a folder outside the repo, set `MQTT_CERT_DIR`, and add the overlay: `docker compose --env-file ../.env -f docker-compose.yml -f docker-compose.tls.yml up`. It publishes 8883 instead of the plaintext ports.

**Known limits:** one shared account per device type, not per device (to be decided with Nihat and Tolga). State is in memory only: after a restart the logs are gone, the gateway does not know the running greens, and a V2I frame younger than `V2I_MAX_AGE_S` could be replayed once. A new simulation session starts a new clock, so the minimum green is not checked across two sessions; the hardware interlock stays authoritative.
