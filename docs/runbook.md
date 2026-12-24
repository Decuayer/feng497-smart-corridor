# Runbook: start, check and stop the system

For a demo on one computer. Needs Docker Desktop; the first build takes several minutes.

## Presentation demo (one command)

Needs Docker, `make` and bash (macOS, Linux, or Git Bash/WSL on Windows). From the repository
root:

```bash
python3 scripts/init_env.py   # once: random secrets in .env
make checkpoints              # once, if ai/checkpoints/ is empty: learned policies, seed 0 (about 90 min each)
make demo                     # build, start, wait until healthy, print URL and logins
make demo-check               # health of backend, dashboard, AI controller, demo data
make demo-stop                # stop the stack (data volumes kept)
```

`make demo` runs `scripts/demo.sh up`. It:

- uses the compose project `smart-corridor` (`COMPOSE_PROJECT_NAME` to change it);
- reads the ports from `DEMO_API_PORT`, `DEMO_DASHBOARD_PORT`, `DEMO_MQTT_PORT` and
  `DEMO_MQTT_WS_PORT` (env, then `.env`, then the defaults 8000/3000/1883/9001);
- in presentation mode (`DEMO_PRESENTATION=1`, the default) starts with max-pressure (S1) on the
  evening overload scenario (`pm_peak_100`) and turns off the simulated camera outages;
- generates the dashboard's replay and green-wave data if they are missing
  (`make demo-data` regenerates them);
- copies the results v3.0 and v2.0 (`ai/reports/`) for the Results and Overview tabs, and writes the
  recorded camera session with its counting accuracy for the Camera tab.

Max-pressure needs no checkpoint. If you switch to a learned policy whose checkpoint is missing, the
bridge falls back to Webster and says so in the control bar.

| Show | Where | Expect |
|---|---|---|
| What the system does | Overview | What is real and what is simulated |
| Congestion now | Live control | Network tiles, level of service per light, MFD point against the critical accumulation; all values from the running simulation |
| Strategy switch | Live control → strategy list | "applied" after the next phase boundary; never mid-yellow |
| Demand, incident | Live control → demand and incident controls | Queues react within a few simulated minutes; only the simulation is changed |
| Shadow baseline | Live control → tick "Shadow baseline" | A second simulation with the same seed under today's plans, next to the active strategy |
| Ambulance | Live control → "Send ambulance" | ETA countdown, the lights on its route turn green one after the other, event log `preemption_started` |
| Where it jams | Congestion | Queues, spillback and route travel times of the running simulation |
| Before / after | Before / after | Same seed: today's plans and the compared strategy side by side |
| Results, recommendation | Results | Scorecard (met / partial / not met / pending), 95 % CIs, options and steps |
| Green wave | Green wave | Time–space diagram with and without the green wave |
| Camera → twin | Camera → twin | Recorded session, counting accuracy, demand source badge |
| Health | System performance | Measured latencies and status of every service |

**Without internet:** run `make demo` once while online. After that it also starts offline: the build fails, the
script says so and starts the images of the last build. The background map stays grey, everything else works.

**Before the talk:** `python scripts/soak.py --minutes 60` runs the demo under load for an hour (strategy
switches, incidents, ambulances) and fails on a crash, a broken signal rule or growing memory.

**If something fails during the talk:** the Before / after, Results and Green wave tabs run
from files and do not need the simulation. Switch to them and continue.

**Live camera (optional, weekdays 09:00–17:00 Istanbul only):** `make demo-live-camera` runs
the edge for at most `LIVE_MINUTES` (default 20) against `tekel-meydani` with one connection,
charged to the budget `LIVE_BUDGET_ID`. It refuses outside the window or when the budget is
spent, and stops on 403/429 or a server-side drop. Select scenario "Live camera" in the
control bar: the twin's demand on the camera's lanes then follows the latest 5-min bin
(ADR 0008). Camera data never reaches a controller.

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
| Camera observability | Dashboard, section "Camera fleet" | Every registry camera from the `fake-camera` service, labelled **SYNTHETIC**, and `tekel-meydani` replaying a real session, labelled **RECORDED** with its date and time: the map groups them when zoomed out, the "Camera fleet" table filters and sorts them, `tekel-meydani` has the lane table, queue chart and "Camera vs simulation" panel. Never used for control |
| Pilot candidates | Map card, tick "Pilot candidates (proposal)" | Proposed extension boxes and candidate junctions from `edge/reports/pilot_candidates/` |
| Camera outage | `docker compose stop fake-camera`, later `docker compose start fake-camera` | Camera OFFLINE, values marked "last known", one `sensor_offline` and one `sensor_online` event; no intersection changes |

The fallback itself is visible in the controllers' reports, not on the dashboard, because the dashboard needs the backend.

**Learned policies.** `make demo` sets them up. By hand: `AI_WITH_TORCH=true`, `AI_CONTROLLER=marl_v2` (or `dqn`, `ippo`) and the matching `AI_CHECKPOINT_*` path under `/app/ai/checkpoints/` in `.env`, then start with `--build`. A policy must be trained on the fixture the bridge runs (`izmir_twin_v2_*`); a missing or mismatched checkpoint falls back to Webster with a log event.

**Local LLM.** Install Ollama on the host, run `ollama pull qwen3:4b-instruct`, and set `LLM_PROVIDER=ollama` in `.env`. Text that fails the grounding check is replaced by the template.

## Live cameras (observability only)

The dashboard's camera section shows IZUM camera numbers next to the simulation. They are never used for signal control, and the source is always labelled (`LIVE · IZUM camera`, `RECORDED · IZUM camera` with the original time, or `SYNTHETIC`). `make demo` replays the newest session of `edge/reports/flows/sessions/`; `DEMO_CAMERA_RECORDING=none make demo` shows synthetic cameras only. The stacks run the synthetic `fake-camera` service: the whole registry fleet, `tekel-meydani` as a 2 Hz stream and the others as snapshot cameras every 30 s (`--fleet`, `--snapshot-every`), with a 15 s outage every 2 minutes. The backend flags a camera STALE after max(`CAMERA_STALE_AFTER_S` (10 s), `CAMERA_STALE_K` (2.5) × its expected interval) without an observation.

**Backend demo mode** (`DEMO_MODE=true`, no Docker) also has a synthetic camera fleet (`DEMO_CAMERA_FLEET`, `DEMO_SNAPSHOT_INTERVAL_S`; about one snapshot camera in ten stays OFFLINE). By default the fleet goes STALE and then OFFLINE for 60 s every 5 minutes, so every state can be shown. For a presentation, keep it ONLINE:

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

## Camera fleet (live, observability only)

Every usable IZUM camera through **one** connection at a time ([ADR 0007](decisions/0007-camera-fleet.md)): `tekel-meydani` as a stream, the others as snapshot visits every few minutes. Live runs contact the municipal server: **only between 09:00 and 17:00 Istanbul time, at most 15 minutes each, and only with Demir's go.** Without `--live` the commands only check the configuration.

1. Stop the synthetic cameras so the dashboard shows only live data: `docker compose stop fake-camera`. Set the `EDGE_MQTT_*` lines in `.env` as in the section above.
2. Dry run, from `edge/` (no contact): `.venv/bin/python -m corridor_edge fleet`. It prints the cameras, the budget and the planned refresh intervals.
3. Fleet run, 15 minutes, one instance (the probe lock), the Mac kept awake, log to a file:

   ```bash
   cd edge && export $(grep -E '^EDGE_MQTT_' ../.env | xargs)
   caffeinate -i .venv/bin/python -m corridor_edge fleet --live --minutes 15 --preview \
     2>&1 | tee ../data/raw/edge_telemetry/fleet_$(date +%Y%m%d_%H%M).log
   ```

   Preview: <http://127.0.0.1:8090> (grid of all cameras, filters, detail pages, fleet status bar with budget, queue, intervals, drop guard and kill switch). At the end the run writes `data/raw/edge_telemetry/fleet_<stamp>.json` (achieved intervals, availability per camera).
4. **Kill switch**, from another terminal; every connection closes within 2 s:

   ```bash
   .venv/bin/python -m corridor_edge fleet-kill            # or: kill -USR1 <pid>, or: touch data/raw/edge_telemetry/KILL
   .venv/bin/python -m corridor_edge fleet-kill --clear    # before the next run; a run refuses to start while it is set
   ```

5. **Ramp test** (only to raise the budget above 1; never during a fleet run): 1, 2, 3 connections, 3 clean minutes each, stops at the first drop that is not a session rotation. About 10 minutes:

   ```bash
   cd edge && caffeinate -i .venv/bin/python -m corridor_edge probe ramp --live --ceiling 3 \
     2>&1 | tee ../data/raw/edge_telemetry/ramp_$(date +%Y%m%d_%H%M).log
   ```

   It writes `edge/reports/probe/ramp_<date>.md` and `.json` with the recommended budget (highest clean level minus one). Only then may `gate.max_connections` in `edge/configs/live.yaml` go up to that value (never above 3); run `fleet-plan` again afterwards.

6. Daytime pictures for drawing lanes: `.venv/bin/python -m corridor_edge fleet-snapshots --live` visits every camera once (same budget and guards) and saves one picture each to `data/raw/izum_snapshots/` (gitignored).

**Stops by itself** on: HTTP 429 on three cameras, server-type failures on 2 cameras (or twice on one) within 5 minutes that the reference camera does not explain, 6 camera faults in 5 minutes, the kill switch, or the end of `--minutes`. Then wait at least an hour before trying again and tell Demir.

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
| Snapshot cameras STALE although the fleet runs | They are STALE only after 2.5 × their expected interval (`CAMERA_STALE_K`); check the preview's fleet bar (paused after a drop? kill switch set?) |
| `fleet` refuses to start | `KILL` flag set (`fleet-kill --clear`), another live command holds the lock, or a budget above 1 without a ramp report |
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
