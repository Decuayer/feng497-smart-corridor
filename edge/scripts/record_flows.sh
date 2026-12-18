#!/usr/bin/env bash
# Live flow recording of tekel-meydani in three weekday sessions (docs/flow_counting.md).
#
#   scripts/record_flows.sh                 # today's sessions (must be a weekday)
#   scripts/record_flows.sh --dry-run       # print the plan, contact nothing
#
# Sessions (Istanbul time): morning 09:00-09:45, midday 12:00-12:30, afternoon 16:10-16:55,
# 120 live minutes in total. Each session waits for its start, records with ONE connection
# (`record-flows`: 09:00-17:00 only, at most 45 min, total budget in the ledger, stop at the
# first counted drop and on 403/429), then counts the session offline (`flows`).
# A session whose end has passed is skipped. If a session stops because of a server guard,
# the remaining sessions are cancelled: only a person decides to connect again.
#
# Run it in the background under caffeinate, e.g.
#   caffeinate -i scripts/record_flows.sh > ../data/raw/tekel_flows/recorder_$(date +%F).log 2>&1 &
# Keep the lid open (macOS sleeps with the lid closed on battery). Never commit the output.
set -u
cd "$(dirname "$0")/.." || exit 1
PY="${EDGE_PYTHON:-.venv/bin/python}"
OUT="../data/raw/tekel_flows"
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1
mkdir -p "$OUT"
LOCK="$OUT/.recorder.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  echo "another record_flows.sh holds $LOCK (remove it only if no recorder runs)"; exit 1
fi
trap 'rmdir "$LOCK"' EXIT

now_s() { date +%s; }
at_s() { TZ=Europe/Istanbul date -j -f "%Y-%m-%d %H:%M" "$(TZ=Europe/Istanbul date +%F) $1" +%s; }
dow=$(TZ=Europe/Istanbul date +%u)
if [ "$dow" -ge 6 ]; then echo "today is a weekend day: run it on a weekday"; exit 1; fi

SESSIONS="morning 09:00 09:45
midday 12:00 12:30
afternoon 16:10 16:55"

echo "$(date -u +%FT%TZ) plan (Istanbul time):"; echo "$SESSIONS"
[ $DRY -eq 1 ] && { "$PY" -m corridor_edge record-flows --session dry; exit 0; }

echo "$SESSIONS" | while read -r name start end; do
  s=$(at_s "$start"); e=$(at_s "$end"); n=$(now_s)
  if [ "$n" -ge "$e" ]; then echo "$name: $end has passed, skipped"; continue; fi
  if [ "$n" -lt "$s" ]; then
    echo "$(date -u +%FT%TZ) $name: waiting until $start"
    sleep $((s - n))
  fi
  n=$(now_s); minutes=$(( (e - n) / 60 ))
  [ "$minutes" -lt 2 ] && { echo "$name: less than 2 min left, skipped"; continue; }
  echo "$(date -u +%FT%TZ) $name: recording $minutes min"
  "$PY" -m corridor_edge record-flows --live --session "$name" --minutes "$minutes"
  rc=$?
  dir=$(ls -dt "$OUT"/*_"$name" 2>/dev/null | head -1)
  if [ -n "$dir" ] && [ -f "$dir/index.jsonl" ]; then
    echo "$(date -u +%FT%TZ) $name: counting offline in $dir"
    "$PY" -m corridor_edge flows "$dir" > "$dir/flows_run.log" 2>&1 || echo "$name: offline count failed (see flows_run.log)"
  fi
  if [ $rc -ne 0 ]; then
    if grep -q '"stop_reason": "server guard\|"stop_reason": "camera answered' "$dir/session.json" 2>/dev/null; then
      echo "$(date -u +%FT%TZ) $name: stopped by a guard; the remaining sessions are cancelled"
      exit 2
    fi
    echo "$(date -u +%FT%TZ) $name: record-flows exited with $rc (not a server guard); continuing"
  fi
done
echo "$(date -u +%FT%TZ) done"
