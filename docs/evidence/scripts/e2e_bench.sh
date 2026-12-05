#!/bin/bash
# Usage: explore/e2e_bench.sh <ocr name> [ids csv]
# Fetches outputs/<name>/ from the private bench repo if missing, runs the Apertus pipeline, scores it.
set -euo pipefail
W=$(cd "$(dirname "$0")/.." && pwd)
NAME=$1
IDS=${2:-$W/explore/out/ocr_bakeoff_bench80.csv}
TEXT=$W/explore/out/ocr_bakeoff/$NAME
OUT=$W/explore/out/runs/${NAME}_$(basename "$IDS" .csv).csv
if [ ! -d "$TEXT" ] || [ -z "$(ls -A "$TEXT")" ]; then
    hf download ${HF_USER:?}/invoice-ocr-bench --repo-type dataset --include "outputs/$NAME/*" \
        --local-dir "$W/explore/out/hf_bench" > /dev/null
    mkdir -p "$TEXT" && cp "$W/explore/out/hf_bench/outputs/$NAME/"*.txt "$TEXT/"
fi
cd "$W/repo"
uv run python -m invoice_pipeline --text-dir "$TEXT" --ids "$IDS" --out "$OUT" | tail -2
make -s score PREDICTIONS="$OUT" ONLY_SUBMITTED=true 2>&1 | grep -E "Extraction score|Classification score|Leaderboard" | sed 's/.*__main__ | //'
