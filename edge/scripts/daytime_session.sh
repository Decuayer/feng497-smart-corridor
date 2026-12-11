#!/usr/bin/env bash
# Daytime session, started by hand (decided by Demir on 2026-12-11; not scheduled anywhere):
#   1. one full-size snapshot of tekel-meydani, to draw its lanes with roi-tool;
#   2. a 90 s pause, so the second connection is not a quick reconnect;
#   3. a 10-minute single-stream check with YOLOv8n on MPS, about 20 annotated pictures
#      (data/raw/izum_annotated/, local only). It stops on two drops of the stream.
# At the end it prints the snapshot path and the exact roi-tool command to run next.
# Usage: edge/scripts/daytime_session.sh [--any-time]
# Only between 09:00 and 16:00 local time unless --any-time: the point is daylight.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

camera=tekel-meydani
py="${EDGE_PYTHON:-.venv/bin/python}"   # tests replace it with a stand-in
pause="${DAYTIME_PAUSE_S:-90}"
hour=$((10#$(date +%H)))
if [[ "${1:-}" != "--any-time" ]] && ((hour < 9 || hour >= 16)); then
  echo "daylight only (09:00-16:00); add --any-time to run anyway" >&2
  exit 1
fi
started="$(date +%Y-%m-%d\ %H:%M)"
log="reports/probe/raw/daytime_$(date +%Y-%m-%d_%H%M).log"
mkdir -p reports/probe/raw
keep_awake=()
if command -v caffeinate >/dev/null; then keep_awake=(caffeinate -i); fi
echo "log: $PWD/$log"

{
  echo "== 1/3 snapshot of $camera ($(date +%H:%M:%S))"
  out="$("${keep_awake[@]}" "$py" -m corridor_edge snapshot "$camera" --live)"
  echo "$out"
  snap="$(printf '%s\n' "$out" | sed -n 's/^saved: //p')"
  [[ -n "$snap" ]] || { echo "no snapshot saved: stopping" >&2; exit 1; }
  echo "== 2/3 pause ${pause} s"
  sleep "$pause"
  echo "== 3/3 10-minute check ($(date +%H:%M:%S))"
  # MQTT goes to EDGE_MQTT_* (default 127.0.0.1:1883); without a broker JSONL still has it all.
  status=0
  EDGE_LIVE__SELECTION__IDS="[\"$camera\"]" EDGE_LIVE__STREAM_IDS="[\"$camera\"]" \
  EDGE_LIVE__GATE__STOP_WINDOW_S=600 EDGE_LIVE__MODEL__DEVICE=mps \
    "${keep_awake[@]}" "$py" -m corridor_edge run --live --minutes 10 --samples-every 30 || status=$?
  ((status == 0)) || echo "!! the check stopped early (exit $status); the snapshot is still fine"
  echo
  echo "== done ($(date +%H:%M:%S)). Snapshot for drawing the lanes:"
  echo "   $snap"
  echo "== next, in a terminal:"
  printf '   cd %q\n' "$PWD"
  printf '   %q -m corridor_edge roi-tool %s --image %q --drawn-on %q\n' \
    "$py" "$camera" "$snap" "snapshot $started"
  printf '   %q -m corridor_edge roi-render %s --image %q\n' "$py" "$camera" "$snap"
} 2>&1 | (trap '' INT; tee -a "$log")
