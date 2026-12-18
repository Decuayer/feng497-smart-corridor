#!/usr/bin/env bash
# Build the presentation pack: presentation/figures (PNG + SVG + FIGURES.md) and
# presentation/video (animated GIFs, gitignored). The texts in presentation/*.md are written by
# hand and quote ai/reports/results_v1.0/REPORT.md.
#
#   make presentation                    # PYTHON=... an environment with ai/requirements.txt
#
# Reads finished runs only. When ai/runs/eval/v1_0 exists (this machine ran the evaluation), the
# results report is rebuilt first; otherwise the committed ai/reports/results_v1.0 is used.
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

if [ -f ai/runs/eval/v1_0/summary.json ]; then
  (cd ai && "$PY" -m corridor_ai.reporting.results_v1_0)
else
  echo "no ai/runs/eval/v1_0 here: using the committed ai/reports/results_v1.0"
fi

DATA=dashboard/public/data
if [ ! -f "$DATA/replay.json.gz" ] || [ ! -f "$DATA/greenwave.json" ]; then
  if [ -n "$SUMO_HOME" ]; then
    (cd ai && "$PY" -m corridor_ai.reporting.demo_data all --out "../$DATA")
  else
    bash scripts/demo.sh data
  fi
fi
mkdir -p "$DATA"
[ -f ai/reports/results_v1.0/results.json ] && cp ai/reports/results_v1.0/results.json "$DATA/results_v1_0.json"

"$PY" -m corridor_ai.reporting.presentation_media
echo "presentation/: figures/ (PNG, SVG, FIGURES.md), video/ (GIF), summary and scripts (*.md)"
