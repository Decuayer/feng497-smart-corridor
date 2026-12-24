# integration/: Simulators, end-to-end tests and demo stack

- **Owner:** Demir Cücü
- **Status:** in progress (simulators, demo stack, end-to-end tests)

## Purpose

Runs the whole system on one computer, without cameras, radios or ESP32 boards.

**Belongs here:** software stand-ins for the hardware, end-to-end tests, demo configuration.

**Does not belong here:** firmware (`hardware/`), camera code (`edge/`), signal decisions (`ai/`).

## Demo stack

`make demo` (`scripts/demo.sh up`) is the one-command way: preflight (Docker, ports, `.env`),
demo data, build, start, wait until healthy. `make demo-check`, `make demo-stop`; the project
name and the host ports come from `COMPOSE_PROJECT_NAME` and `DEMO_*_PORT`, and the dashboard's
API URL and the backend's CORS origin follow those ports. The root
[`docker-compose.yml`](../docker-compose.yml) starts everything; the [runbook](../docs/runbook.md)
has the demo flow.

| Profile | Contains |
|---|---|
| `demo` | Broker, backend, dashboard, AI bridge with SUMO, briefing service, fake ESP32 controllers |
| `bench` | The same without SUMO and AI: random queues, controllers on their local plan |
| `tools` | `fake-v2i`, for `docker compose run --rm fake-v2i` |

## End-to-end tests

They need the running `demo` stack and use it from outside (REST, WebSocket, MQTT).

```bash
DEMO_SPEED=2 BRIEFING_INTERVAL_S=20 docker compose --profile demo up --build -d --wait
python -m pytest integration/e2e -q
docker compose --profile "*" down -v
```

They check that telemetry reaches the WebSocket, controllers apply the AI's commands, an emergency keeps one `correlation_id` from the signed frame to the controller, a 6 s yellow and five forged V2I frames are rejected, the AI cannot write to `control/...`, the briefing is grounded, and a backend outage means local control.

The outage test stops and restarts the backend, so its log history is lost.

Against a second stack next to the demo (other project name and ports), run the tests from the
same checkout that started it:

```bash
export COMPOSE_PROJECT_NAME=corridor-pr DEMO_API_PORT=18000 DEMO_DASHBOARD_PORT=13000 \
       DEMO_MQTT_PORT=11883 DEMO_MQTT_WS_PORT=19001
bash scripts/demo.sh up
E2E_API=http://localhost:18000 E2E_DASHBOARD=http://localhost:13000/ E2E_PROJECT=corridor-pr \
  python -m pytest integration/e2e -q
bash scripts/demo.sh stop
```

`test_control.py` covers the runtime control (ADR 0009): controller switch at a phase boundary,
"Send ambulance" with a pre-clear, and 422/403 for an unknown controller or a viewer.

## Simulators

| Simulator | Stands in for | Account | Where |
|---|---|---|---|
| `testbench.fake_esp32` | The six ESP32 controllers (Tolga) | `controller` | here |
| `testbench.fake_v2i` | Transponder and V2I gateway (Tolga) | `v2i` | here |
| `fake_edge.py` | Cameras with random queues (Nihat) | `simulator` | [`backend/simulator/`](../backend/simulator/) |
| `corridor_ai.bridge` | Cameras and transponders that see SUMO | `edge`, `v2i` | [`ai/`](../ai/README.md#live-bridge) |

Do not run `fake_edge.py` and the bridge's cameras together: both would report queues for the same lights.

```bash
python3 -m venv integration/.venv && source integration/.venv/bin/activate
pip install -r integration/requirements-dev.txt
cd integration

python -m testbench.fake_esp32 --env-file ../.env              # --speed N as for the bridge
python -m testbench.fake_esp32 --env-file ../.env --fault stuck:lozan@30 --fault hang:montro@30
python -m testbench.fake_v2i --env-file ../.env --duration 90  # one ambulance trip
python -m testbench.fake_v2i --env-file ../.env --attack replay

python -m pytest tests -q                                      # no broker, no SUMO
```

PowerShell: activate with `integration\.venv\Scripts\Activate.ps1`; the other commands are the same.

### What the fake ESP32 does

- **Commands:** follows the commands that the backend forwards. It checks limits, phase and sequence again, waits for the 10 s minimum green, then shows 3 s yellow and 1 s all-red.
- **Local plan:** used when the backend is offline or silent for 25 s, when the broker is gone, or when no new command follows a green.
- **Watchdog:** flashing yellow when the firmware stops for 1000 ms, then all-red and the local plan.
- **Interlock:** sits between the firmware and the lamps. Conflicting greens lock the light out until a restart.

**Limits.** It shows the logic, not the electronics: the 35 ms reaction time of the interlock can only be measured on the real board. The conflict matrix is derived from the phase plans, and the local plan has fixed greens instead of adaptive Webster (both **ASSUMPTION**, Tolga decides). A hanging board still reports its state, which a real one may not.

`fake_v2i` is a radio only. For each trip the bridge adds a vehicle to SUMO, which gets the green wave. That vehicle drives at SUMO's speed, so the position on the dashboard (from the radio) and the green lights can differ. For a synchronised demo, let the bridge send its own ambulance: `kill -USR1 <pid>`.

## Broker benchmark

`bench/mqtt_throughput.py` measures the MQTT broker against the proposal's limit of 500 messages per second. It needs a broker of its own (commands in the file), never the demo's. Result of 2026-12-24 on the development computer: 2,000 messages/s of 2.2 kB with QoS 1, none lost, p95 delay 1.3 ms ([data](bench/mqtt_throughput.json)). This is not a field network.
