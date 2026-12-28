# Izmir Smart Corridor

Adaptive traffic-signal control and emergency green corridors for the Alsancak–Konak network in Izmir, studied in a SUMO digital twin.

[![CI](https://github.com/Decuayer/feng497-smart-corridor/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/Decuayer/feng497-smart-corridor/actions/workflows/ci.yml)

## Overview

Fixed-time signal plans react poorly to peak-hour demand, incidents and emergency vehicles. This capstone project (FENG 497, Izmir University of Economics) compares fixed, rule-based and learned signal control on a digital twin of the corridor, clears a green wave for emergency vehicles, and shows the running system to operators on the web and on a phone.

**Everything is simulation.** The project never controls a real traffic light, and its results are not field results.

## Status

**Work in progress.** Development happens on `develop`.

| Module | State |
|---|---|
| `ai/` signal control, emergency corridor, forecasting, briefings | In progress; simulation results published |
| `simulation/` SUMO twin and scenarios | Built; misses the count-accuracy target in the peaks |
| `backend/` FastAPI, MQTT, WebSocket | In progress; no persistent storage yet |
| `dashboard/` operator web app | In progress |
| `mobile/` operator app | In progress; no signed release |
| `edge/` camera detection and queue estimation | In progress; not benchmarked on the target device |
| `hardware/` V2I radio, relay board, fail-safe | Planned; no firmware in the repository |
| `analysis/` queueing, Webster, cost analysis | Planned |

## Features

- **Signal strategies in one simulation:** fixed plans, re-timed plans, vehicle-actuated control, max-pressure and reinforcement-learning policies.
- **Safety limits for every strategy:** 10–60 s green, 3 s yellow, 1 s all-red. The two published evaluations recorded 0 violations in 2,844 runs.
- **Emergency green corridor** that pre-clears the next lights and then hands control back.
- **Backend gateway** that validates every signal command and verifies signed emergency requests.
- **Web dashboard** with live map, queues, KPIs, emergency tracking and event log.
- **Mobile app** (Flutter) with live status, map, control, alerts and an example route comparison.
- **One-command demo stack** with simulated cameras, radios and signal controllers, covered by end-to-end tests in CI.

## Results against the targets

Simulation only, on the twin `izmir_twin_v2`. Changes are relative to today's signal plans, which are **assumed**. ± is a 95 % confidence interval over 12 test seeds.

| KPI | Target | Measured change | Target met? |
|---|---|---|---|
| Average travel time | 24.5 → 17.0 min | −11.6 % ± 5.0 | **No** |
| Waiting time at the six pilot intersections | 85 → 55 s | **+19.4 % ± 5.0 (worse)** | **No** |
| CO₂ emissions | 185 → 148 g/km | −13.9 % ± 2.5 | **No** |
| Emergency travel time | 12.0 → 4.5 min over 3 km | −47.0 % ± 1.9 | **No** |
| Edge inference latency | under 85 ms | p95 15.7–19.8 ms on a development Mac | **Open:** target device not tested |
| Fail-safe response | under 35 ms | not measured | **Open** |
| Signal safety violations | 0 | 0 | Yes |

These rows use max-pressure control (S1) in an evening scenario that was later found to be about a third above a normal evening ([results v2.0](ai/reports/results_v2.0/REPORT.md)).

The later evaluation uses the corrected evening demand ([results v3.0](ai/reports/results_v3.0/REPORT.md)). Change in total delay:

| Strategy | Morning peak | Evening peak |
|---|---|---|
| B1, re-timed fixed plans | −9.6 % ± 4.0 | −4.4 % ± 3.5 (not clear) |
| S1, max-pressure | −12.7 % ± 5.0 | −6.2 % ± 2.6 |
| S3-select, learned choice of lights | −17.6 % ± 4.0 | −8.0 % ± 2.9 |

In the evening peak, S3-select shows no clear advantage over B1 or S1.

## Architecture

```mermaid
flowchart LR
  EDGE["edge/<br/>camera queues"] -->|MQTT| API["backend/<br/>FastAPI + command gateway"]
  EV["Emergency request<br/>(simulated radio)"] -->|MQTT| API
  API --> AI["ai/<br/>signal control + green corridor"]
  AI <-->|TraCI| SUMO["simulation/<br/>SUMO twin"]
  AI -->|signal commands| API
  API -->|validated commands| CTRL["Signal controllers<br/>(simulated)"]
  API <-->|REST + WebSocket| DASH["dashboard/"]
  API <-->|REST + WebSocket| MOB["mobile/"]
```

Live camera numbers are for display only and never reach the controllers. Message formats are in [`shared/contracts/`](shared/contracts/).

## Tech Stack

- **AI and simulation:** Python, PyTorch, SUMO, TraCI
- **Backend:** FastAPI, Mosquitto (MQTT), Docker Compose
- **Web:** Next.js 16, React 19
- **Mobile:** Flutter 3.47
- **Edge:** YOLOv8n, OpenCV

## Getting Started

You need Docker with Compose 2.24+, `make` and Python 3.

```bash
git clone -b develop https://github.com/Decuayer/feng497-smart-corridor.git
cd feng497-smart-corridor
python3 scripts/init_env.py   # once: creates .env with random secrets
make demo                     # builds, starts, prints the dashboard URL and logins
make demo-check               # health check
make demo-stop
```

Trained policies are not in the repository. Without them the demo starts with Webster control; `make checkpoints` trains them (about 75 minutes on a laptop CPU).

See [`docs/runbook.md`](docs/runbook.md) for details and troubleshooting, and each module's README for its own setup.

## Dataset

A cleaned, English version of open Izmir traffic data is on Kaggle: **[Izmir Traffic Counts, Speeds and Incidents](https://www.kaggle.com/datasets/demircc/izmir-traffic-counts-speeds-incidents)** (CC BY 4.0). It has vehicle counts, route speeds and road incidents from 2020 to 2026. The [starter notebook](https://www.kaggle.com/code/demircc/izmir-traffic-starter) shows data quality and basic patterns.

Source: Izmir Metropolitan Municipality, [Izmir Open Data Portal](https://acikveri.bizizmir.com). The Kaggle files are a modified copy with other column names, so they do not replace the local files described in [`data/README.md`](data/README.md).

## Known Limitations

- The twin misses the usual count-accuracy target (GEH) in both peaks. Use the numbers to compare strategies, not to predict savings in Izmir.
- Today's signal plans are assumed, not taken from field data.
- Max-pressure makes the slowest side streets wait longer and needs working detectors. S3-select has not been tested with failing detectors.
- Emergency preemption can still cause gridlock in some fixed-time scenarios ([#4](https://github.com/Decuayer/feng497-smart-corridor/issues/4)).
- Firmware, relay board and radio hardware are not implemented here.
- The mobile app has no push notifications, GPS telemetry or signed release. The Android build was not tested on a device.

## Roadmap

1. Spillback-aware emergency preemption ([#4](https://github.com/Decuayer/feng497-smart-corridor/issues/4))
2. Test S3-select with failing detectors
3. Benchmark edge inference on the target device
4. Persistent storage in the backend
5. Push notifications and a signed mobile release
6. Firmware and fail-safe timing tests

## Team and ownership

| Name | Area |
|---|---|
| Öykü Doğa Dabak | Digital twin and scenarios |
| Demir Cücü | Signal control, emergency corridor, forecasting, integration |
| Ario Bashiri | Backend, web dashboard and **mobile app** |
| Nihat Efe Kargı | Edge vision |
| Tolga Uçar | V2I and hardware |
| Ayça Avcı | Queueing and cost analysis |

**Supervisor:** Assoc. Prof. Dr. Mehmet Türkan

See [CONTRIBUTING.md](CONTRIBUTING.md) for branches, commits and reviews.

## License

The project's code is under the [MIT License](LICENSE). Third-party parts keep their own terms:

- **Map data:** © OpenStreetMap contributors, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The SUMO networks are derived from it.
- **Ultralytics YOLOv8:** AGPL-3.0. It is an optional dependency of `edge/`; neither the package nor its weights are included. Distributing software that includes it brings AGPL-3.0 obligations or needs an Ultralytics enterprise licence.
- **Eclipse SUMO:** EPL-2.0, installed as a dependency.
- Municipal traffic data is not included in this repository; see [Dataset](#dataset).
