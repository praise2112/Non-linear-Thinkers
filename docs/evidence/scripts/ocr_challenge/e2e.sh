#!/bin/bash
# Usage: explore/ocr_challenge/e2e.sh <run name> <text dir> <ids csv> [second text dir]
# Runs the repo pipeline on one OCR text dir and scores it; output in explore/out/ocr_challenge/runs/.
set -euo pipefail
W=$(cd "$(dirname "$0")/../.." && pwd)
NAME=$1 TEXT=$(realpath "$2") IDS=$(realpath "$3")
OUT=$W/explore/out/ocr_challenge/runs/$NAME.csv
SECOND=()
if [ -n "${4:-}" ]; then SECOND=(--second-text-dir "$(realpath "$4")"); fi
cd "$W/repo"
uv run python -m invoice_pipeline --text-dir "$TEXT" --ids "$IDS" --out "$OUT" "${SECOND[@]}" > "${OUT%.csv}.log" 2>&1
echo "$NAME: $(make -s score PREDICTIONS="$OUT" ONLY_SUBMITTED=true 2>&1 | grep -E 'Extraction score|Classification score|Leaderboard' | sed 's/.*__main__ | //' | tr '\n' ' ')"
