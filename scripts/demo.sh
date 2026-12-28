#!/usr/bin/env bash
# The presentation demo on one computer (docs/runbook.md). Simulation only: nothing here ever
# commands a real traffic light.
#
#   scripts/demo.sh up            # preflight, demo data, build and start (presentation mode)
#   scripts/demo.sh check         # is everything up and reporting?
#   scripts/demo.sh stop          # stop and remove the stack and its volumes
#   scripts/demo.sh data          # (re)generate the replay and green-wave data only
#   scripts/demo.sh live-camera   # Tekel camera live into the demo: weekdays 09:00-17:00 only
#   scripts/demo.sh preflight     # the checks of `up`, nothing started
#
# Presentation mode (default for `up`): max-pressure (S1) starts, no simulated camera outages, simulation speed
# DEMO_SPEED (default 1). `DEMO_PRESENTATION=0 scripts/demo.sh up` keeps the .env settings.
# Never kills a process it did not start: a busy port is reported, not freed.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PROJECT="${COMPOSE_PROJECT_NAME:-smart-corridor}"
DC=(docker compose -p "$PROJECT" --env-file .env)
DATA="dashboard/public/data"
DQN_CKPT="ai/checkpoints/s2_dqn_queue/izmir_twin_v2_pm_peak_100/v2_seed0/model_final.pt"
IPPO_CKPT="ai/checkpoints/s2_ippo_queue/izmir_twin_v2_pm_peak_100/v2_seed0/model_final.pt"
MARL_CKPT="ai/checkpoints/s3_hold20/izmir_twin_v2_pm_peak_100/v2_seed0/model_final.pt"

say() { printf '%s\n' "$*"; }
ok() { printf '  ok    %s\n' "$*"; }
warn() { printf '  WARN  %s\n' "$*"; }
fail() { printf '  FAIL  %s\n' "$*"; exit 1; }

env_value() { # value of KEY in .env (empty when absent)
  sed -n "s/^$1=//p" .env 2>/dev/null | tail -1
}

port_of() { # host port: the environment, else .env, else the default
  local v="${!1:-}"
  [ -n "$v" ] || v=$(env_value "$1")
  printf '%s' "${v:-$2}"
}

preflight() {
  say "preflight"
  command -v docker >/dev/null || fail "docker is not installed (https://docs.docker.com/get-docker/)"
  docker info >/dev/null 2>&1 || fail "docker is installed but not running: start Docker Desktop"
  docker compose version >/dev/null 2>&1 || fail "docker compose v2 is missing"
  ok "docker $(docker info --format '{{.ServerVersion}}'), $(docker compose version --short)"

  if [ ! -f .env ]; then
    python3 scripts/init_env.py >/dev/null || fail "scripts/init_env.py failed"
    ok ".env created with random secrets (scripts/init_env.py)"
  else
    python3 scripts/init_env.py >/dev/null || fail "scripts/init_env.py failed"
    ok ".env present (missing secrets filled in, none changed)"
  fi

  local running
  running=$("${DC[@]}" ps -q 2>/dev/null | wc -l | tr -d ' ')
  for spec in "API:DEMO_API_PORT:$(port_of DEMO_API_PORT 8000)" \
              "dashboard:DEMO_DASHBOARD_PORT:$(port_of DEMO_DASHBOARD_PORT 3000)" \
              "MQTT:DEMO_MQTT_PORT:$(port_of DEMO_MQTT_PORT 1883)"; do
    IFS=: read -r what key port <<<"$spec"
    if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1 || nc -z 127.0.0.1 "$port" 2>/dev/null; then
      if [ "$running" -gt 0 ]; then
        ok "port $port ($what) is in use by this demo, already running"
      else
        local who
        who=$(lsof -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null | awk 'NR==2 {print $1" (pid "$2")"}')
        fail "port $port ($what) is used by ${who:-another program}. Stop it yourself, or set $key in .env (this script never kills other programs)"
      fi
    else
      ok "port $port ($what) free"
    fi
  done

  if [ -f "$DQN_CKPT" ]; then
    ok "DQN checkpoint $DQN_CKPT"
    export AI_WITH_TORCH=true
  else
    warn "no DQN checkpoint ($DQN_CKPT): switching to DQN falls back to Webster and says so."
    warn "train one with: make checkpoints   (about 90 min on a laptop)"
  fi
  [ -f "$IPPO_CKPT" ] && ok "IPPO checkpoint present" || warn "no IPPO checkpoint: switching to IPPO falls back to Webster"
  [ -f "$MARL_CKPT" ] && ok "MARL v2 checkpoint present" || warn "no MARL v2 checkpoint: switching to MARL v2 falls back to Webster"
}

# Camera-calibrated scenarios built in simulation/ (ADR 0008) -> the control bar's list.
scenario_list() {
  python3 - "$DATA/scenarios.json" <<'PY'
import json, pathlib, sys
rows = []
for cal in sorted(pathlib.Path("simulation/scenarios/izmir_twin_v2").glob("camera_calibrated_*/calibration.json")):
    c = json.loads(cal.read_text("utf-8"))
    name = cal.parent.name
    rows.append({"id": name, "label": f"Camera session {c.get('start_local', name)[:16].replace('T', ' ')}",
                 "geh_share_below_5": c.get("geh_share_below_5")})
pathlib.Path(sys.argv[1]).write_text(json.dumps({"camera_calibrated": rows}, indent=1), "utf-8")
print(f"  camera-calibrated scenarios: {len(rows)}")
PY
}

data() {
  say "demo data (simulation output, gitignored)"
  mkdir -p "$DATA"
  if [ -f ai/reports/results_v2.0/results.json ]; then
    cp ai/reports/results_v2.0/results.json "$DATA/results_v2_0.json"
    ok "results: ai/reports/results_v2.0/results.json"
  else
    warn "no ai/reports/results_v2.0/results.json: the Results tab says so"
  fi
  if [ -f ai/reports/results_v3.0/results.json ]; then
    cp ai/reports/results_v3.0/results.json "$DATA/results_v3_0.json"
    ok "results: ai/reports/results_v3.0/results.json"
  else
    warn "no ai/reports/results_v3.0/results.json: the Results tab shows v2.0 only"
  fi
  PYTHONPATH=ai/src python3 -m corridor_ai.reporting.camera_twin --out "$DATA/camera_twin.json" \
    || warn "no camera_twin.json: the Camera tab shows no recorded session"
  scenario_list
  local core=1 areas="" a known
  # a new area needs no change here: the list comes from the contracts
  known=$(python3 -c 'import json; print(*(a["twin"] for a in json.load(open("backend/app/contracts/registry.json"))["areas"]))')
  if [ -f "$DATA/replay/index.json" ] && [ -f "$DATA/greenwave.json" ] && [ "${1:-}" != "--force" ]; then
    ok "replay and green-wave data present ($DATA)"
    core=0
  fi
  for a in $known; do
    if [ -f "$DATA/replay/$a/index.json" ] && [ "${1:-}" != "--force" ]; then
      ok "recording of pilot area $a present"
    else
      areas="$areas $a"
    fi
  done
  [ "$core" = 1 ] || [ -n "$areas" ] || return 0
  "${DC[@]}" --profile demo build ai-bridge >/dev/null
  local run=("${DC[@]}" --profile demo run --rm --no-deps -T -v "$ROOT/$DATA:/out" ai-bridge)
  if [ "$core" = 1 ]; then
    "${run[@]}" python -m corridor_ai.reporting.replay_v2 --strategies b0 s1_acyclic --out /out/replay
    "${run[@]}" python -m corridor_ai.reporting.demo_data greenwave --out /out
    ok "replay (b0, s1_acyclic) and green wave written to $DATA"
  fi
  for a in $areas; do
    "${DC[@]}" --profile demo run --rm --no-deps -T -e "CORRIDOR_TWIN=$a" -v "$ROOT/$DATA:/out" ai-bridge \
      python -m corridor_ai.reporting.replay_v2 --scenario am_peak_100 --strategies b0 b1 s1_acyclic \
      --out "/out/replay/$a"
    ok "recording of pilot area $a written"
  done
}

# The dashboard calls the API from the browser (URL fixed at build time) and the backend allows
# only the dashboard's origin. On other ports both follow the ports, unless set by hand.
follow_ports() {
  local api web v
  api=$(port_of DEMO_API_PORT 8000); web=$(port_of DEMO_DASHBOARD_PORT 3000)
  if [ -z "${NEXT_PUBLIC_API_URL:-}" ]; then
    v=$(env_value NEXT_PUBLIC_API_URL)
    case "$v" in ""|http://localhost:8000) export NEXT_PUBLIC_API_URL="http://localhost:$api" ;; esac
  fi
  if [ -z "${CORS_ORIGINS:-}" ]; then
    v=$(env_value CORS_ORIGINS)
    case "$v" in ""|http://localhost:3000,http://127.0.0.1:3000)
      export CORS_ORIGINS="http://localhost:$web,http://127.0.0.1:$web" ;; esac
  fi
}

up() {
  local t0=$SECONDS
  preflight
  follow_ports
  if [ "${DEMO_PRESENTATION:-1}" = "1" ]; then
    export AI_CONTROLLER="${AI_CONTROLLER:-max_pressure}" FAKE_CAMERA_OUTAGE_EVERY_S=0
    export AI_CHECKPOINT_DQN="${AI_CHECKPOINT_DQN:-/app/$DQN_CKPT}"
    export AI_CHECKPOINT_IPPO="${AI_CHECKPOINT_IPPO:-/app/$IPPO_CKPT}"
    export AI_CHECKPOINT_MARL_V2="${AI_CHECKPOINT_MARL_V2:-/app/$MARL_CKPT}"
    say "presentation mode: start controller $AI_CONTROLLER, no simulated camera outages"
  fi
  local recording="${DEMO_CAMERA_RECORDING:-$(env_value DEMO_CAMERA_RECORDING)}"
  if [ -z "$recording" ]; then # the newest session of every camera; names start with the date
    recording="$(cd edge/reports/flows/sessions 2>/dev/null && for f in *.replay.json; do
      [ -f "$f" ] && echo "$f $(sed -n 's/.*"camera_id":"\([^"]*\)".*/\1/p' "$f")"
    done | sort -r | awk '!seen[$2]++ {print $1}' | paste -sd, - || true)"
  fi
  [ "$recording" = none ] && recording=""
  export DEMO_CAMERA_RECORDING="$recording"
  [ -n "$recording" ] && say "camera recordings (labelled RECORDED): ${recording//,/ }"
  # read-only login for the live twin (camera bins -> simulated demand only, ADR 0008)
  local viewer
  viewer=$(env_value AUTH_USERS | tr ';' '\n' | awk -F: '$3 == "viewer" {print $1":"$2; exit}')
  export LIVE_TWIN_API_LOGIN="${LIVE_TWIN_API_LOGIN:-$viewer}"
  data
  say "build and start (first time: several minutes)"
  if ! "${DC[@]}" --profile demo build; then # for example without internet, or a full disk
    "${DC[@]}" --profile demo config --images | sort -u | xargs docker image inspect >/dev/null 2>&1 \
      || fail "the build failed (see above) and no earlier images exist; the first start needs internet"
    warn "the build failed (see above): starting the images of the last build"
  fi
  "${DC[@]}" --profile demo up --no-build -d --wait
  say ""
  say "ready after $((SECONDS - t0)) s"
  say "  dashboard  http://localhost:$(port_of DEMO_DASHBOARD_PORT 3000)"
  say "  logins     AUTH_USERS in .env (user:password:role; operator or admin may control)"
  say "  check      make demo-check     stop: make demo-stop"
}

check() {
  local api="http://localhost:$(port_of DEMO_API_PORT 8000)"
  local web="http://localhost:$(port_of DEMO_DASHBOARD_PORT 3000)"
  say "check"
  "${DC[@]}" --profile demo ps --format '  {{.Service}}: {{.State}} {{.Health}}'
  curl -fsS "$api/health" >/dev/null && ok "backend $api/health" || fail "backend not answering at $api"
  curl -fsS "$web/" >/dev/null && ok "dashboard $web" || fail "dashboard not answering at $web"
  local user pass
  IFS=: read -r user pass _ <<<"$(env_value AUTH_USERS | cut -d';' -f1)"
  local token
  token=$(curl -fsS -X POST "$api/api/v1/auth/login" -H 'content-type: application/json' \
    -d "{\"username\":\"$user\",\"password\":\"$pass\"}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
  # The AI reports once its 30-min warm-up is simulated: one to two minutes after the start.
  local i
  for i in $(seq 36); do
    curl -fsS "$api/api/v1/ai/runtime" -H "authorization: Bearer $token" 2>/dev/null \
      | grep -q '"controller"' && break
    [ "$i" = 1 ] && say "  waiting for the simulation's warm-up (up to 3 min)"
    sleep 5
  done
  curl -fsS "$api/api/v1/ai/runtime" -H "authorization: Bearer $token" | python3 -c '
import json, sys
r = json.load(sys.stdin) or {}
rt = r.get("runtime") or r
if not rt:
    sys.exit("  FAIL  the AI simulation is not reporting (ai/status)")
print("  ok    AI: controller %s, scenario %s, demand %s, speed x%s%s" % (
    rt.get("controller"), rt.get("scenario"), rt.get("demand_source"), rt.get("speed"),
    ("; NOTICE: " + rt["notice"]) if rt.get("notice") else ""))'
  for f in replay/index.json greenwave.json results_v2_0.json results_v3_0.json; do
    [ -f "$DATA/$f" ] && ok "recorded data $f" || warn "missing $DATA/$f (make demo-data)"
  done
}

stop() {
  "${DC[@]}" --profile "*" down -v --remove-orphans
  ok "demo stopped and removed (project $PROJECT)"
}

live_camera() {
  # Municipal server protection: weekdays 09:00-17:00 Istanbul time, one connection, the
  # persistent tekel-meydani stream only, the shared live-minute ledger (120 min, sessions of at
  # most 45 min), stop at the first drop and on 403/429. The edge enforces the same limits again.
  local dow hm
  dow=$(TZ=Europe/Istanbul date +%u)
  hm=$(TZ=Europe/Istanbul date +%H%M)
  if [ "$dow" -ge 6 ] || [ "$hm" -lt 0900 ] || [ "$hm" -ge 1700 ]; then
    fail "live camera only on weekdays 09:00-17:00 Istanbul time (now $(TZ=Europe/Istanbul date '+%a %H:%M')). Use the recorded demo instead."
  fi
  [ -n "$("${DC[@]}" ps -q backend 2>/dev/null)" ] || fail "start the demo first: make demo"
  local py="${EDGE_PYTHON:-edge/.venv/bin/python}"
  [ -x "$py" ] || fail "edge environment missing: see edge/README.md (or set EDGE_PYTHON)"
  local minutes="${LIVE_MINUTES:-20}"
  say "Tekel camera live for at most $minutes min (ledger and 17:00 may shorten it); Ctrl+C stops"
  say "Camera numbers set only the demo's demand display; they never choose a signal (ADR 0006)."
  (
    cd edge
    EDGE_MQTT_HOST=127.0.0.1 EDGE_MQTT_PORT="$(port_of DEMO_MQTT_PORT 1883)" \
      EDGE_MQTT_USERNAME=edge EDGE_MQTT_PASSWORD="$(env_value MQTT_EDGE_PASSWORD)" \
      "../$py" -m corridor_edge run --live --minutes "$minutes" \
      --budget-id "${LIVE_BUDGET_ID:-presentation-2026-12}"
  )
}

case "${1:-up}" in
  up) up ;;
  check) check ;;
  stop) stop ;;
  data) data "${2:-}" ;;
  preflight) preflight ;;
  live-camera) live_camera ;;
  *) say "usage: scripts/demo.sh up|check|stop|data [--force]|preflight|live-camera"; exit 2 ;;
esac
