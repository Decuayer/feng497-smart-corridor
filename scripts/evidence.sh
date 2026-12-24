#!/usr/bin/env bash
# make evidence: everything of the evidence pack that this computer can build (presentation/EVIDENCE.md).
# Real data and results are read from committed files or local caches; nothing contacts the cameras.
#   EVIDENCE_VIDEOS=0  keeps the existing videos (drawing them repeats SUMO runs, about 12 min)
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"
export PYTHONPATH="$PWD/ai/src"
run() { echo "== $*"; "$PY" -m "$@"; }

run corridor_ai.reporting.evidence_real
if [ "${EVIDENCE_VIDEOS:-1}" = 1 ]; then
  run corridor_ai.reporting.evidence_videos --only jam before_after ambulance areas --package s1_acyclic --seed 2000
fi
run corridor_ai.reporting.evidence_docx
run corridor_ai.reporting.evidence_deck
run corridor_ai.reporting.evidence_index
"$PY" scripts/check_numbers.py
