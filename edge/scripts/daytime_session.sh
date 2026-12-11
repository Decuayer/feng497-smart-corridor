#!/usr/bin/env bash
# Daytime session, started by hand (decided by Demir on 2026-12-11; not scheduled anywhere):
#   1. one full-size snapshot of tekel-meydani, to draw its lanes with roi-tool;
#   2. a 90 s pause, so the second connection is not a quick reconnect;
#   3. a 10-minute single-stream check with YOLOv8n on MPS, about 20 annotated pictures
#      (data/raw/izum_annotated/, local only). It stops on two drops of the stream.
# Usage: edge/scripts/daytime_session.sh [--any-time]
# Only between 09:00 and 16:00 local time unless --any-time: the point is daylight.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

camera=tekel-meydani
hour=$((10#$(date +%H)))
if [[ "${1:-}" != "--any-time" ]] && ((hour < 9 || hour >= 16)); then
  echo "daylight only (09:00-16:00); add --any-time to run anyway" >&2
  exit 1
fi
log="reports/probe/raw/daytime_$(date +%Y-%m-%d_%H%M).log"
mkdir -p reports/probe/raw
keep_awake=()
if command -v caffeinate >/dev/null; then keep_awake=(caffeinate -i); fi
echo "log: $PWD/$log"

{
  echo "== snapshot $(date)"
  "${keep_awake[@]}" .venv/bin/python -m corridor_edge snapshot "$camera" --live
  echo "== pause 90 s"
  sleep 90
  echo "== 10-minute check $(date)"
  # MQTT goes to EDGE_MQTT_* (default 127.0.0.1:1883); without a broker JSONL still has it all.
  EDGE_LIVE__SELECTION__IDS="[\"$camera\"]" EDGE_LIVE__STREAM_IDS="[\"$camera\"]" \
  EDGE_LIVE__GATE__STOP_WINDOW_S=600 EDGE_LIVE__MODEL__DEVICE=mps \
    "${keep_awake[@]}" .venv/bin/python -m corridor_edge run --live --minutes 10 --samples-every 30
  echo "== done $(date)"
  echo "next: .venv/bin/python -m corridor_edge roi-tool $camera --image <snapshot above> --drawn-on 'snapshot <date time>'"
} 2>&1 | (trap '' INT; tee -a "$log")
