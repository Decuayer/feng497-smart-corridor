# Izmir Smart Corridor

**AI-Driven Adaptive Traffic Flow Optimization and Emergency Green-Corridor Management System Using Digital Twin Simulation and Edge V2I**

[![CI](https://github.com/Decuayer/feng497-smart-corridor/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Decuayer/feng497-smart-corridor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Status](https://img.shields.io/badge/status-in%20development-yellow)

Izmir Smart Corridor is a multidisciplinary capstone project (FENG 497, Izmir University of Economics). It builds an adaptive traffic-signal control system for the Alsancak–Konak arterial network in Izmir. Edge cameras estimate lane queues. Emergency vehicles request priority over authenticated V2I radio links. A SUMO digital twin of the corridor is used to train and validate multi-agent reinforcement-learning signal controllers and a proactive emergency green-corridor algorithm. Operators supervise the system through a web dashboard. All validation happens in simulation and in hardware-in-the-loop testbenches; the system never interferes with live municipal controllers.

## Problem and objectives

Fixed-time signal plans on Izmir's central arteries react poorly to peak-hour demand, incidents and emergency vehicles. The project aims to:

- reduce travel time, intersection waiting time and CO₂ emissions with adaptive multi-agent signal control;
- cut emergency-vehicle transit time with a proactive green wave that pre-clears the next intersections on the vehicle's route;
- forecast short-term congestion and give operators grounded natural-language briefings;
- stay safe: every controller respects fixed signal limits, a hardware interlock prevents conflicting greens, and the system falls back to local adaptive Webster control if the network or the learned policy fails.

**Pilot area:** bounding box 38.4150–38.4410 N, 27.1250–27.1550 E. Six multi-phase intersections: Alsancak Station, Lozan, Montrö, Basmane, Çankaya, Konak Pier. A 3 km pilot corridor is used for the emergency KPI. Bornova, Karşıyaka, Balçova and Buca are modelled only as secondary regions for macro routing.

**Signal safety limits (all controllers):** min green 10 s · max green 60 s · yellow 3 s · all-red 1 s.

## Architecture

```mermaid
flowchart LR
  subgraph L1["1 · Edge sensing — edge/"]
    CAM["Cameras<br/>1920×1080 → 640×640"] --> DET["YOLOv8-nano · TensorRT<br/>ROI lane queue estimation<br/>target under 85 ms"]
    IZUM["Public IZUM cameras<br/>(corridor_edge, DRAFT)"]
  end
  subgraph L2["2 · Communication & V2I — hardware/"]
    EV["Emergency vehicle transponder<br/>RF/LoRa 433/868 MHz · BLE<br/>HMAC/AES"]
    ESP["ESP32 relay driver<br/>HW green-conflict interlock (under 35 ms)<br/>1000 ms watchdog → flashing yellow"]
    LAMP["Signal heads<br/>12 V DC logic → 220 V AC"]
  end
  subgraph L5["5 · Backend & dashboard — backend/, dashboard/"]
    MQTT[("Mosquitto<br/>MQTT")]
    API["FastAPI<br/>REST · WebSocket<br/>BPR routing service"]
    DASH["Operator dashboard<br/>React / Next.js"]
    MOB["Mobile app<br/>(TBD owner)"]
  end
  subgraph L4["4 · AI & optimisation — ai/, analysis/"]
    MARL["MARL signal control<br/>PPO / DQN"]
    EMG["Emergency green corridor"]
    FCL["Forecasting +<br/>LLM decision support"]
    ANA["Queueing · Webster ·<br/>BPR/DTA · CO₂ (analysis/)"]
  end
  subgraph L3["3 · Digital twin — simulation/"]
    SUMO["SUMO network from OSM<br/>O/D from IZUM counts<br/>rush hour · accident · emergency"]
  end

  DET -->|queue_telemetry| MQTT
  EV -->|emergency_request| MQTT
  MQTT <--> API
  API -->|telemetry, verified emergency_request| MARL
  API -->|verified emergency_request| EMG
  MARL <-->|TraCI| SUMO
  EMG <-->|TraCI| SUMO
  MARL -->|signal_command| API
  EMG -->|signal_command| API
  API -->|signal_command via MQTT| ESP
  ESP --> LAMP
  API <-->|WebSocket / REST| DASH
  API <-->|routing, GPS telemetry| MOB
  API -->|system_log_event| FCL
  ANA -.->|baseline parameters| MARL
  IZUM -.->|camera_observation, camera_health<br/>read-only| MQTT
  API -.->|cameras: observability only| DASH
```

The dashed IZUM branch is **observability only**: the backend keeps camera numbers in their own store and shows them on the dashboard, labelled `LIVE · IZUM camera` or `SYNTHETIC`. They never reach the AI, the command gateway or a controller ([ADR 0006](docs/decisions/0006-live-camera-observability.md)).

Message formats are defined in [`shared/contracts/`](shared/contracts/) and summarised in [`docs/interfaces.md`](docs/interfaces.md). More detail, including the team's deployment diagrams, is in [`docs/architecture/`](docs/architecture/).

## KPI targets

| KPI | Fixed-time baseline | Target |
|---|---|---|
| Average travel time (peak) | 24.5 min | 17.0 min |
| Intersection waiting time | 85 s | 55 s |
| Emergency transit time over 3 km | 12.0 min | 4.5 min |
| CO₂ emissions | 185 g/km | 148 g/km |
| Edge inference latency | — | under 85 ms |
| Fail-safe response | — | under 35 ms |

### Measured so far

Simulation only, on our digital twin `izmir_twin_v2` with the counted morning peak and an evening peak estimated from it. Change of the total delay against today's signal plans, which are **assumed**; 12 test seeds, ± 95 % interval ([results v3.0](ai/reports/results_v3.0/REPORT.md)):

| Option | Morning peak | Evening peak | Evening overload |
|---|---|---|---|
| B1, re-timed fixed plans | −9.6 % ± 4.0 | −4.4 % ± 3.5, not clear | −19.0 % ± 2.5 |
| S1, max-pressure | −12.7 % ± 5.0 | −6.2 % ± 2.6 | −27.7 % ± 3.2 |
| **S3-select, learned choice of the lights to adapt** | **−17.6 % ± 4.0** | **−8.0 % ± 2.9** | −22.1 % ± 4.4 |

- **Against the targets above** (S1 in the evening overload, [results v2.0](ai/reports/results_v2.0/REPORT.md)): travel time (−11.6 %), CO₂ (−13.9 %) and ambulance trips (−47.0 %) improve but stay below target. Waiting time at the six pilots is **not met**: it rises by 19 % under S1.
- **S1 has a price:** the slowest side streets wait longer, and it needs working detectors. S3-select shows no such rise, but it was not tested with failing detectors.
- **Safety:** 0 violations of the signal limits in 2,844 runs.
- **The twin is not a perfect copy:** it misses the usual count accuracy target (GEH) in both peaks. The numbers compare strategies; they do not predict savings in Izmir.

What we advise the city: [recommendation](docs/congestion/RECOMMENDATION.md).

## Repository layout

```
.
├── ai/            MARL signal control, emergency green corridor, forecasting, LLM decision support (Demir)
├── analysis/      Queueing models, Webster baseline, BPR/DTA formulation, CO₂ and CAPEX/OPEX (Ayça)
├── backend/       FastAPI + MQTT/Mosquitto + WebSocket/REST, BPR routing service (Ario)
├── dashboard/     React/Next.js operator dashboard (Ario)
├── mobile/        Flutter operator app for Android and iOS (Ario)
├── edge/          Camera data pipeline, YOLOv8-nano/TensorRT, ROI queue estimation (Nihat)
├── hardware/      V2I radio + auth, ESP32 relay board, fail-safe interlock, watchdog (Tolga)
├── integration/   Hardware simulators, end-to-end tests, demo stack (Demir)
├── simulation/    OSM→SUMO network, TraCI integration, O/D matrices, scenarios (Öykü)
├── shared/contracts/  Cross-team interfaces: intersection ids, MQTT topics, JSON Schemas (DRAFT)
├── data/          Data source documentation; raw/ and processed/ are gitignored
├── docs/          Architecture, ADRs, interface summary, meeting-notes template
├── scripts/       Repo-wide helper scripts (contract validation, size checks)
└── .github/       CODEOWNERS, PR/issue templates, CI workflow
```

## Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | 3.10+ (**ASSUMPTION**: minimum not yet tested) | Tested with **Python 3.14.4** on macOS |
| SUMO | ≥ 1.18; tested with **1.28.0** | Supported install: the pip package **`eclipse-sumo`** (bundles `sumo`, `sumo-gui`, `netconvert`, `netgenerate`, and `tools/`), plus `traci` and `sumolib` |
| Node.js | 22.12+ | Dashboard only, without Docker |
| Docker | with Compose 2.24+ | Only for the whole system |

### Clone

```bash
git clone https://github.com/Decuayer/feng497-smart-corridor.git
cd feng497-smart-corridor
```

### Python environment and SUMO

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r ai/prototype/requirements.txt      # installs eclipse-sumo, traci, sumolib, torch, ...

# SUMO_HOME must point at the SUMO bundled inside the venv:
export SUMO_HOME="$(python -c 'import sumo; print(sumo.SUMO_HOME)')"
sumo --version
```

With the pip package, `SUMO_HOME` is `<venv>/lib/python<X.Y>/site-packages/sumo`. Activating the venv puts the `sumo` binaries on `PATH`. Do **not** point `SUMO_HOME` at a Homebrew or system SUMO path unless that install actually exists. To make this permanent, add the `export` line to `.venv/bin/activate` or to your shell profile.

## Run the demo

Needs Docker and `make`. SUMO, cameras, radios and signal controllers are simulated; nothing
here ever commands a real traffic light.

```bash
python3 scripts/init_env.py   # once: random secrets in .env
make demo                     # build + start; prints the dashboard URL (http://localhost:3000) and logins
make demo-check               # backend, dashboard, AI controller and demo data healthy?
```

`make demo-stop` stops it. Without trained policies in `ai/checkpoints/`, run `make checkpoints`
once (about 75 min on a laptop CPU) or the demo starts with Webster. The plain compose command
still works: `docker compose --profile demo up --build -d`.

Demo flow, logins, Windows commands and troubleshooting: [`docs/runbook.md`](docs/runbook.md).
Presentation pack (figures, Turkish demo script, slide outline): [`presentation/`](presentation/README.md).

## Quick start per module

| Module | Quick start | Status |
|---|---|---|
| `ai/` | `pip install -r ai/requirements-dev.txt && pip install -e ai --no-deps`, then the one-line experiments in [ai/README.md](ai/README.md#experiments-one-line-each) | in progress |
| `simulation/` | see [simulation/README.md](simulation/README.md) | planned |
| `backend/` | see [backend/README.md](backend/README.md) | in progress |
| `dashboard/` | see [dashboard/README.md](dashboard/README.md) | in progress |
| `mobile/` | see [mobile/README.md](mobile/README.md) | in progress |
| `integration/` | see [integration/README.md](integration/README.md) | in progress |
| `edge/` | `python edge/prototypes/izum_live_detection.py` (optional AGPL dependency; see [edge/README.md](edge/README.md)) | in progress |
| `hardware/` | see [hardware/README.md](hardware/README.md) | planned |
| `analysis/` | see [analysis/README.md](analysis/README.md) | planned |
| contracts | `pip install -r scripts/requirements-contracts.txt && python scripts/validate_contracts.py` | draft |

Configuration is read from environment variables. `python3 scripts/init_env.py` creates `.env` from [`.env.example`](.env.example) and fills in random secrets. `.env` is gitignored.

## Team and ownership

| Area | Owner | Folder |
|---|---|---|
| Digital twin: OSM→SUMO network, TraCI integration, O/D matrices, scenarios | Öykü Doğa Dabak (CE) | `simulation/` |
| MARL signal control, emergency green corridor, traffic forecasting and LLM decision support | Demir Cücü (CE) | `ai/` |
| Distributed backend (FastAPI, MQTT/Mosquitto, WebSocket, REST), BPR routing service | Ario Bashiri (CE) | `backend/` |
| Web operator dashboard (React/Next.js) | Ario Bashiri (CE) | `dashboard/` |
| Edge vision: IZUM camera data pipeline, synthetic images, YOLOv8-nano/TensorRT, ROI queue estimation | Nihat Efe Kargı (EEE) | `edge/` |
| V2I (RF/LoRa/BLE, HMAC/AES), ESP32 relay board, fail-safe interlock, watchdog | Tolga Uçar (EEE) | `hardware/` |
| Queueing models, Webster baseline, BPR/DTA formulation, fuel/CO₂ and CAPEX/OPEX analysis | Ayça Avcı (IE) | `analysis/` |
| Mobile operator app (Flutter) | Ario Bashiri (CE) | `mobile/` |

**Supervisor:** Assoc. Prof. Dr. Mehmet Türkan.

See [CONTRIBUTING.md](CONTRIBUTING.md) for branching, commits, reviews and code style.

## Licence

MIT. Copyright © 2026 FENG 497 Group 08 – Izmir University of Economics. See [LICENSE](LICENSE) and [ADR 0001](docs/decisions/0001-repo-structure.md).

## Third-party licences and attribution

- **Ultralytics YOLOv8** is licensed under **AGPL-3.0**. It is an *optional* dependency of `edge/` only. It is never bundled with or vendored into this repository, and model weights are not committed. Anyone distributing software that includes Ultralytics must meet AGPL-3.0 obligations or obtain an Ultralytics enterprise licence.
- **Map data © OpenStreetMap contributors, available under the Open Database License (ODbL 1.0).** The SUMO network fixture in `ai/sim_fixtures/osm_alsancak_v0/` is derived from OpenStreetMap data.
- **Eclipse SUMO** is licensed under EPL-2.0 (with GPL-2.0-or-later as a secondary licence). It is installed as a dependency, not bundled.
- Data from İzmir Metropolitan Municipality (IZUM, ESHOT) is **not** committed; see [data/README.md](data/README.md).
