#!/bin/bash
# Usage: [IDS=<csv>] score_texts.sh <name> <dir of train LightOn texts>: runs the pipeline at deafb52 (shared Apertus cache) and scores.
# Default IDS is the fixed 100-invoice train subset.
set -euo pipefail
W=$(cd "$(dirname "$0")/../.." && pwd)
NAME=$1 TEXTS=$(realpath "$2")
S=$W/explore/out/quant/runs/$NAME
mkdir -p "$S"
cd "$W/explore/quant/pipeline_deafb52"
uv run python -m invoice_pipeline --text-dir "$TEXTS" --ids "${IDS:-$W/explore/out/fastocr/train100_ids.csv}" --out "$S/pred.csv" \
  --second-text-dir "$W/explore/out/fastocr/paddle400" 2>&1 | tail -3 | tee "$S/calls.txt"
make -s score PREDICTIONS="$S/pred.csv" ONLY_SUBMITTED=true 2>&1 | grep -E 'Leaderboard|Extraction score|Classification score' | sed 's/.*__main__ | //' | tee "$S/score.txt"
