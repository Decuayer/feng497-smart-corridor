#!/usr/bin/env bash
# Long availability run of the camera probe, for a normal terminal (macOS or Linux).
#   edge/scripts/probe_night.sh [run-id] [duration] [repeat-every]
# Ctrl+C stops it. The same command with the same run-id continues where it stopped.
# One instance at a time (the probe holds a lock). Keep a MacBook's lid open: caffeinate stops
# idle sleep only.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

run_id="${1:-$(date +%Y-%m-%d)_6h}"
duration="${2:-6h}"
every="${3:-10m}"
log="reports/probe/raw/${run_id}.log"
mkdir -p reports/probe/raw

cmd=(.venv/bin/python -m corridor_edge probe
  --run-id "$run_id" --duration "$duration" --repeat-every "$every")
if command -v caffeinate >/dev/null; then cmd=(caffeinate -i "${cmd[@]}"); fi

echo "run $run_id, log: $PWD/$log"
# tee ignores Ctrl+C so that the last lines of the probe still reach the log.
"${cmd[@]}" 2>&1 | (trap '' INT; tee -a "$log")
