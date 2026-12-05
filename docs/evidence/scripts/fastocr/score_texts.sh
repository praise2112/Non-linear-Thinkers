#!/bin/bash
# Usage: [IDS=<csv>] [REPO=<checkout>] score_texts.sh <name> <dir of train LightOn texts>: runs the pipeline (worktree code, shared Apertus cache) and scores.
set -euo pipefail
W=$(cd "$(dirname "$0")/../.." && pwd)
NAME=$1 TEXTS=$(realpath "$2")
S=$W/explore/out/fastocr/runs/$NAME
mkdir -p "$S"
cd "${REPO:-$W/explore/wt_fastocr}"
uv run python -m invoice_pipeline --text-dir "$TEXTS" --ids "${IDS:-$W/data/train.csv}" --out "$S/train400.csv" \
  --second-text-dir "$W/explore/out/fastocr/paddle400" --cache-dir "$W/repo/.cache/apertus" 2>&1 | tail -3 | tee "$S/calls.txt"
make -s score PREDICTIONS="$S/train400.csv" ONLY_SUBMITTED=true 2>&1 | grep -E 'Leaderboard|Extraction score|Classification score' | sed 's/.*__main__ | //' | tee "$S/score.txt"
