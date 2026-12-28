#!/usr/bin/env bash
# Live flow recording of tekel-meydani in three weekday sessions (docs/flow_counting.md).
#
#   scripts/record_flows.sh                 # today's sessions (must be a weekday)
#   scripts/record_flows.sh --date 2026-12-21   # wait for that day first (at most 4 days ahead)
#   scripts/record_flows.sh --peaks         # morning and afternoon only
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
# Keep the lid open. Never commit the output.
# Power: a morning session was lost because the Mac slept on battery. The script therefore refuses
# to start on battery, checks again before every session (no connection on battery) and logs the
# `pmset` state each time. Without `pmset` (not a Mac) the check is skipped.
set -u
cd "$(dirname "$0")/.." || exit 1
PY="${EDGE_PYTHON:-.venv/bin/python}"
OUT="../data/raw/tekel_flows"
DRY=0; DATE=""; PEAKS=0
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --peaks) PEAKS=1 ;;
    --date) DATE="${2:-}"; shift ;;
    *) echo "unknown option $1"; exit 1 ;;
  esac
  shift
done

on_mains() {
  command -v pmset >/dev/null || return 0
  local state; state="$(pmset -g batt | head -1)"
  echo "$(date -u +%FT%TZ) power: $state; sleep blocked by: $(pmset -g assertions | grep -c 'PreventUserIdleSystemSleep named') process(es)"
  case "$state" in *"AC Power"*) return 0 ;; *) return 1 ;; esac
}
if ! on_mains && [ $DRY -eq 0 ]; then
  echo "on battery: plug the Mac in and start again (nothing was scheduled)"; exit 1
fi
mkdir -p "$OUT"
LOCK="$OUT/.recorder.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  echo "another record_flows.sh holds $LOCK (remove it only if no recorder runs)"; exit 1
fi
trap 'rmdir "$LOCK"' EXIT

now_s() { date +%s; }
at_s() { TZ=Europe/Istanbul date -j -f "%Y-%m-%d %H:%M" "$(TZ=Europe/Istanbul date +%F) $1" +%s; }
if [ -n "$DATE" ]; then
  start_s=$(TZ=Europe/Istanbul date -j -f "%Y-%m-%d %H:%M" "$DATE 08:55" +%s) || exit 1
  wait_s=$((start_s - $(now_s)))
  if [ $wait_s -gt $((4 * 86400)) ]; then echo "$DATE is more than 4 days away"; exit 1; fi
  if [ $wait_s -gt 0 ] && [ $DRY -eq 0 ]; then
    echo "$(date -u +%FT%TZ) waiting for $DATE 08:55 Istanbul time"
    while [ "$(now_s)" -lt "$start_s" ]; do sleep 60; done
  fi
  if [ $DRY -eq 0 ] && [ "$(TZ=Europe/Istanbul date +%F)" != "$DATE" ]; then
    echo "woke up after $DATE: nothing recorded"; exit 1
  fi
fi
dow=$(TZ=Europe/Istanbul date +%u)
[ -n "$DATE" ] && dow=$(date -j -f "%Y-%m-%d" "$DATE" +%u)
if [ "$dow" -ge 6 ]; then echo "today is a weekend day: run it on a weekday"; exit 1; fi

SESSIONS="morning 09:00 09:45
midday 12:00 12:30
afternoon 16:10 16:55"

[ $PEAKS -eq 1 ] && SESSIONS=$(echo "$SESSIONS" | grep -v '^midday')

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
  if ! on_mains; then echo "$name: on battery, skipped (no connection made)"; continue; fi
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
