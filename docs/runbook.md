# Runbook: start, check and stop the system

For a demo on one computer. Needs Docker Desktop; the first build takes several minutes.

## Start

| Step | macOS / Linux | Windows PowerShell |
|---|---|---|
| Secrets, once | `python3 scripts/init_env.py` | `python scripts\init_env.py` |
| Everything, with SUMO | `docker compose --profile demo up --build -d` | same |
| Without SUMO and AI | `docker compose --profile bench up --build -d` | same |

Run only one profile at a time, from the repository root. Then open <http://localhost:3000>. The logins are on the line `AUTH_USERS=` in `.env`, as `name:password:role;...`.

Faster simulation (bridge and controllers use the same speed):

```bash
DEMO_SPEED=4 docker compose --profile demo up -d
```

```powershell
$env:DEMO_SPEED = "4"; docker compose --profile demo up -d
```

## What to show

| Show | How | Expect |
|---|---|---|
| Live control | Open the dashboard | 6/6 pilots online, queues move, controllers `remote` |
| Green corridor | `docker compose kill -s SIGUSR1 ai-bridge` | An ambulance appears within seconds; its lights turn green one after the other |
| Forged request | `docker compose run --rm fake-v2i --attack replay` | Event log: "V2I frame rejected". Others: `tampered`, `unknown-key`, `stolen-id`, `stale` |
| Safe fallback | `docker compose stop backend`, later `docker compose start backend` | Dashboard "Disconnected", then the events of the outage |
| Briefing | Wait for `BRIEFING_INTERVAL_S` (60 s) | Summary with fact numbers that can be looked up |
| Camera observability | Dashboard, section "Live cameras" | `tekel-meydani` labelled **SYNTHETIC** (the `fake-camera` service), lane table, queue chart, "Live camera vs simulation" panel. Never used for control |
| Camera outage | `docker compose stop fake-camera`, later `docker compose start fake-camera` | Camera OFFLINE, values marked "last known", one `sensor_offline` and one `sensor_online` event; no intersection changes |

The fallback itself is visible in the controllers' reports, not on the dashboard, because the dashboard needs the backend.

**Trained policy.** Set `AI_WITH_TORCH=true` and `BRIDGE_POLICY=ai/checkpoints/<algo>/osm_corridor_v1/<run>/model_final.pt` in `.env`, then start with `--build`. The policy must be trained on `osm_corridor_v1` in control mode `six`.

**Local LLM.** Install Ollama on the host, run `ollama pull qwen3:4b-instruct`, and set `LLM_PROVIDER=ollama` in `.env`. Text that fails the grounding check is replaced by the template.

## Live cameras (observability only)

The dashboard's "Live cameras" section shows IZUM camera numbers next to the simulation. They are never used for signal control, and live and synthetic data are always labelled (`LIVE · IZUM camera` or `SYNTHETIC`). The stacks run the synthetic `fake-camera` service; it has a 15 s outage every 2 minutes. The backend flags a camera STALE after `CAMERA_STALE_AFTER_S` (10 s) without an observation.

**Backend demo mode** (`DEMO_MODE=true`, no Docker) also has a synthetic camera. By default it goes STALE and then OFFLINE for 60 s every 5 minutes, so every state can be shown. For a presentation, keep it ONLINE:

```bash
DEMO_MODE=true MQTT_ENABLED=false DEMO_CAMERA_OUTAGES=false uvicorn app.main:app --port 8000   # in backend/
```

```powershell
$env:DEMO_MODE="true"; $env:MQTT_ENABLED="false"; $env:DEMO_CAMERA_OUTAGES="false"; uvicorn app.main:app --port 8000
```

**A real edge run against the compose broker.** `corridor_edge run --live` reads the public IZUM stream: **that contacts the municipal server, so ask Demir first** and keep to the limits in [`edge/docs/live_vision.md`](../edge/docs/live_vision.md). Without `--live` it only checks the configuration. The edge publishes with the broker account `edge`, which may write only the camera topics:

1. Start a stack (`--profile demo` or `--profile bench`). The broker listens on `127.0.0.1:1883`.
2. In `.env`, set `EDGE_MQTT_USERNAME=edge` and `EDGE_MQTT_PASSWORD=` to the value of `MQTT_EDGE_PASSWORD` (same file). Leave `EDGE_MQTT_HOST=127.0.0.1`, `EDGE_MQTT_PORT=1883`.
3. Run, from `edge/`:

   ```bash
   export $(grep -E '^EDGE_MQTT_' ../.env | xargs)     # only the EDGE_MQTT_* lines
   .venv/bin/python -m corridor_edge run --live --minutes 10
   ```

   ```powershell
   Get-Content ..\.env | Select-String '^EDGE_MQTT_' | ForEach-Object { $k, $v = $_.Line -split '=', 2; Set-Item "env:$k" $v }
   .venv\Scripts\python -m corridor_edge run --live --minutes 10
   ```

4. Check: `curl -H "Authorization: Bearer <token>" http://localhost:8000/api/v1/cameras/tekel-meydani` (token from `POST /api/v1/auth/login`) or the dashboard. While `fake-camera` also runs, both publish for `tekel-meydani`; stop it first (`docker compose stop fake-camera`) so the card shows only the live source.

The stream URL stays in `edge/configs/cameras.local.yaml` (gitignored); nothing but numbers and box coordinates goes over the broker.

## Check

```bash
docker compose ps                              # all running, backend healthy
curl http://localhost:8000/ready               # PowerShell: curl.exe
docker compose logs -f ai-bridge               # controller in use, commands, link changes
```

| Symptom | Likely cause |
|---|---|
| Compose stops with "missing - run scripts/init_env.py" | No `.env`, or created before a new key existed. The script only adds missing keys |
| Backend restarts again and again | `docker compose logs backend`: it refuses unsafe login settings |
| `container name "/traffic-..." is already in use` | The stack of `backend/docker-compose.yml` is still running. Stop it first |
| A message never arrives | The broker drops what the account may not write: `backend/mqtt/acl.template` |
| Dashboard loads, login fails at once | The backend is not ready, or the page was opened under an address that is not in `CORS_ORIGINS` |
| Controllers stay `local_webster` | No commands: check `ai-bridge`; commands start with the first phase change |
| Camera card says "No cameras" or STALE | `docker compose logs fake-camera`; `/api/v1/metrics` → `cameras.rejected_by_reason` counts dropped camera messages |
| Edge run publishes, the card stays empty | `EDGE_MQTT_USERNAME`/`PASSWORD` not the `edge` account: the broker drops the messages silently |

## Stop

```bash
docker compose --profile "*" down -v
docker ps                                      # no smart-corridor-... or traffic-... left
```

`down` matters: containers that are only stopped can come back with Docker. Data is kept in memory, so logs and briefings are gone afterwards.

## Parts without Docker

Backend in demo mode: [`backend/README.md`](../backend/README.md). Dashboard: [`dashboard/README.md`](../dashboard/README.md). Bridge on the host, e.g. with `--gui`: [`ai/README.md`](../ai/README.md#live-bridge). Simulators: [`integration/README.md`](../integration/README.md).

## Not for real streets

The simulators and the demo stack are for one computer. Before a hardware bench is connected: TLS on the broker (`backend/docker-compose.tls.yml`), `BIND_ADDR` only on an isolated network, speed 1, and Tolga's interlock and watchdog in place.
