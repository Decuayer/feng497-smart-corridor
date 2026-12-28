#!/usr/bin/env bash
# Build the presentation pack: presentation/figures (PNG + SVG + FIGURES.md) and
# presentation/video (MP4 with ffmpeg, else GIF; gitignored). The texts in presentation/*.md are written by
# hand and quote ai/reports/results_v2.0/REPORT.md.
#
#   make presentation                    # PYTHON=... an environment with ai/requirements.txt
#
# Reads finished runs only. When ai/runs/congestion/final/runs.jsonl exists (this machine ran the
# registered evaluation), the results report and the numbers of the recommendation are rebuilt
# first; otherwise the committed ai/reports/results_v2.0 is used.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x _local/venvs/ai/bin/python ]; then PY=_local/venvs/ai/bin/python; else PY=python3; fi
fi
case "$PY" in */*) PY="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")" ;; esac
"$PY" -c 'import matplotlib, pandas, scipy' 2>/dev/null \
  || { echo "need matplotlib, pandas and scipy: PYTHON=<venv with ai/requirements.txt> make presentation"; exit 1; }
export PYTHONPATH="$PWD/ai/src${PYTHONPATH:+:$PYTHONPATH}"
SUMO_HOME="$("$PY" -c 'import sumo; print(sumo.SUMO_HOME)' 2>/dev/null || true)"
export SUMO_HOME

RUNS="${RESULTS_RUNS:-ai/runs/congestion/final/runs.jsonl}"
if [ -f "$RUNS" ]; then
  "$PY" -m corridor_ai.reporting.results_v2_0 --runs "$RUNS" --out ai/reports/results_v2.0/results.json
  "$PY" -m corridor_ai.reporting.recommendation
else
  echo "no $RUNS here: using the committed ai/reports/results_v2.0"
fi

DATA=dashboard/public/data
bash scripts/demo.sh data   # results, camera session, replay and green wave of the dashboard

"$PY" -m corridor_ai.reporting.presentation_media
echo "presentation/: figures/ (PNG, SVG, FIGURES.md), video/ (MP4 or GIF), summary and scripts (*.md)"
