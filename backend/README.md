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
└── requirements.txt, requirements-dev.txt
```

## Interfaces

- **Consumes:** [`queue_telemetry`](../shared/contracts/schemas/queue_telemetry.schema.json), raw V2I frames (TBD), [`signal_command`](../shared/contracts/schemas/signal_command.schema.json) from `ai/`, [`system_log_event`](../shared/contracts/schemas/system_log_event.schema.json) from every module.
- **Produces:** verified [`emergency_request`](../shared/contracts/schemas/emergency_request.schema.json), `signal_command` to the ESP32 controllers, REST/WebSocket APIs, the log store.
- Topic tree: [`shared/contracts/mqtt_topics.md`](../shared/contracts/mqtt_topics.md). **Owner: Ario.** Please confirm or change the drafts.

## Implemented so far

- **Subscribes** (prefix from `MQTT_TOPIC_PREFIX`, default `izmir/corridor/v1`): `edge/+/queue` (`queue_telemetry`), `edge/+/status` (plain `online`/`offline` for now, ASSUMPTION until the heartbeat is defined) and `emergency/request` (`emergency_request`, only `auth.verified = true` is accepted). Messages are validated with Pydantic models that mirror the DRAFT v0.1.0 schemas; invalid ones are counted and dropped.
- **Aggregation (ASSUMPTION):** lanes of one approach are combined for the dashboard: longest lane queue, mean occupancy, summed counts. `intersection_id` must be one of the six ids in `intersections.yaml`.
- **REST** (all need a login except `/health` and `/auth/login`): `/intersections`, `/intersections/{id}`, `/intersections/{id}/history`, `/emergencies`, `/metrics`, `/links` (`PUT` needs admin), `POST /route/recommend`. **WebSocket** `/ws?ticket=...` with one-time tickets from `POST /auth/ws-ticket`.
- **Auth:** JWT (HS256), roles `admin` / `operator`, login rate limiting. Without `AUTH_USERS` it falls back to demo users and logs a warning.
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

# Tests and lint
python -m pytest tests -m "not sumo" -q
ruff check . && black --check .
```

With Docker (broker + backend, optional fake edge devices):

```bash
cd backend
docker compose up --build                  # mosquitto + backend
docker compose --profile sim up --build    # also the fake edge devices
```

**Known limits:** the dev broker allows anonymous access (see `mqtt/mosquitto.conf`); production needs TLS, per-client credentials and topic ACLs. State is in memory only. Payloads of `edge/.../status`, `v2i/emergency/raw` and `control/.../state` are TBD in the contract.
