# backend/: Distributed backend and BPR routing service

- **Owner:** Ario Bashiri (CE)
- **Status:** in progress (MVP: MQTT ingest, REST/WebSocket API, login, BPR routing, demo mode). Not yet done: log store, signal-command forwarding, V2I verification, fallback trigger.

## Purpose

The integration hub of the system. It runs the MQTT broker (Eclipse Mosquitto) and FastAPI services (REST + WebSocket). It verifies emergency requests, forwards telemetry and commands between modules, stores system logs, and serves the dashboard and the mobile app. It also hosts the BPR link-delay dynamic routing service.

## Scope

**Belongs here:** FastAPI app; MQTT client/bridge; Mosquitto configuration (with no credentials committed); HMAC/AES verification of V2I requests on the server side, in agreement with Tolga; forwarding of `signal_command` messages to the ESP32 controllers; the log store; the REST/WebSocket API for the dashboard and the mobile app; the BPR routing service; the fallback-to-Webster trigger when the central link fails.

**Does not belong here:** signal-control decisions (`ai/`), firmware (`hardware/`), the dashboard UI (`dashboard/`), the analytical BPR/DTA formulation (`analysis/`).

## Sub-structure

```
backend/
├── app/          # FastAPI app: main (REST + WebSocket), auth, config, models, normalize, state, ws, demo
├── mqtt/         # consumer.py (contract topics in), mosquitto.conf (dev broker config)
├── routing/      # bpr.py: BPR link delay + incremental assignment
├── simulator/    # fake_edge.py: contract-shaped fake edge devices (dev/demo only)
├── tests/        # pytest, no SUMO needed (includes schema checks against shared/contracts)
├── docker-compose.yml, Dockerfile
└── requirements.txt, requirements-dev.txt, requirements.lock (exact versions for the image)
```

## Interfaces

- **Consumes:** [`queue_telemetry`](../shared/contracts/schemas/queue_telemetry.schema.json), raw V2I frames (TBD), [`signal_command`](../shared/contracts/schemas/signal_command.schema.json) from `ai/`, [`system_log_event`](../shared/contracts/schemas/system_log_event.schema.json) from every module.
- **Produces:** verified [`emergency_request`](../shared/contracts/schemas/emergency_request.schema.json), `signal_command` to the ESP32 controllers, REST/WebSocket APIs, the log store.
- Topic tree: [`shared/contracts/mqtt_topics.md`](../shared/contracts/mqtt_topics.md). **Owner: Ario.** Please confirm or change the drafts.

## Implemented so far

- **Subscribes** (prefix from `MQTT_TOPIC_PREFIX`, default `izmir/corridor/v1`): `edge/+/queue` (`queue_telemetry`), `edge/+/status` (`device_status`) and `emergency/request` (`emergency_request`). Messages are [v0.2](../shared/contracts/mqtt_topics.md): envelope + payload, validated in strict mode with the generated models in `app/contracts/` and checked against the light registry. Invalid messages are counted, logged without their content and dropped; repeated `message_id`s are dropped.
- **Aggregation (ASSUMPTION):** lanes of one approach are combined for the dashboard: longest lane queue, mean occupancy, summed counts. Approaches are labelled `N`, `NE`, ..., `E2` for a second arm. Queue KPIs use the six pilots only.
- **REST** under `/api/v1` (interactive docs at `/docs`). All need a login except `/auth/login`: `/registry` (all lights), `/intersections`, `/intersections/{id}`, `/intersections/{id}/history`, `/emergencies`, `/metrics`, `/links` (`PUT` needs admin), `POST /route/recommend` (operator). **WebSocket** `/api/v1/ws?ticket=...` with one-time tickets from `POST /auth/ws-ticket`. The same paths without `/api/v1` still work but are deprecated.
- **Operations** (no login): `/health` (process alive), `/ready` (503 until the broker is connected), `/prometheus` (metrics).
- **Auth:** JWT (HS256), roles `viewer` < `operator` < `admin`, login rate limiting, `POST /auth/logout` revokes the token. It **fails closed**: outside demo mode the backend refuses to start without `AUTH_USERS` and a `JWT_SECRET` of 32+ characters, or with `AUTH_ENABLED=false`. The public demo users (`admin` / `operator`) exist only with `DEMO_MODE=true`.
- **Demo mode:** `DEMO_MODE=true MQTT_ENABLED=false` generates contract-shaped data for all six intersections and a moving ambulance, with no broker.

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

- No anonymous access. Each client has its own account (`backend`, `ai`, `edge`, `v2i`, `controller`, `simulator`); one with an empty password is not created. [`mqtt/acl.template`](mqtt/acl.template) lists what each may read and write. Only `backend` can publish to `control/...`.
- A denied **publish** is dropped silently at QoS 0 and 1 for MQTT 3.1.1 clients. If messages go missing, check the ACL first.
- Ports are published on `127.0.0.1` only. `BIND_ADDR` opens them for an isolated hardware bench.
- TLS: put `ca.crt`, `server.crt` (DNS name `mosquitto`) and `server.key` in a folder outside the repo, set `MQTT_CERT_DIR`, and add the overlay: `docker compose --env-file ../.env -f docker-compose.yml -f docker-compose.tls.yml up`. It publishes 8883 instead of the plaintext ports.

**Known limits:** one shared account per device type, not per device (to be decided with Nihat and Tolga). State is in memory only. Payloads of `edge/.../status`, `v2i/emergency/raw` and `control/.../state` are TBD in the contract.
