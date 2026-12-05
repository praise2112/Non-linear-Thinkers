#!/bin/bash
# Usage: explore/score400.sh <out name> : runs the pipeline on all 400 train invoices (3 sets in parallel) and test, scores train. REPO=<checkout> runs another worktree.
# LIGHTON=<dir> reads the LightOn texts of all 3 train sets from one folder and skips test.
set -euo pipefail
W=$(cd "$(dirname "$0")/.." && pwd)
NAME=$1
S=$W/explore/out/runs/$NAME
mkdir -p "$S"
cd "${REPO:-$W/repo}"
# SECOND=1 also passes the PP-OCRv6 text of each set.
P=$W/explore/out/ocr_bakeoff
second() { if [ "${SECOND:-}" = 1 ]; then echo --second-text-dir "$P/$1"; fi; }
run() { uv run python -m invoice_pipeline --text-dir "$1" --ids "$2" --out "$3" $4 | tail -2; }
run "${LIGHTON:-$P/lighton4_hf}" "$W/explore/out/ocr_bakeoff_bench80.csv" "$S/bench80.csv" "$(second paddle_v6)" &
run "${LIGHTON:-$P/heldout_lighton4}" "$W/explore/out/heldout120.csv" "$S/heldout119.csv" "$(second paddle_v6_heldout)" &
run "${LIGHTON:-$P/fresh_lighton4}" "$W/explore/out/fresh201.csv" "$S/fresh201.csv" "$(second paddle_v6_fresh)" &
if [ -z "${LIGHTON:-}" ]; then
  uv run python -m invoice_pipeline --text-dir "$W/explore/out/ocr_lighton/test4" --out "$S/test.csv" $(second paddle_v6_test) | tail -2 &
fi
wait
python3 - "$S" <<'PY'
import csv, sys
S = sys.argv[1]
rows = [r for n in ("bench80", "heldout119", "fresh201") for r in csv.DictReader(open(f"{S}/{n}.csv"))]
with open(f"{S}/train400.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), "train rows")
PY
for n in bench80 heldout119 fresh201 train400; do
  echo "$n: $(make -s score PREDICTIONS="$S/$n.csv" ONLY_SUBMITTED=true 2>&1 | grep -E 'Leaderboard|Extraction score|Classification score' | sed 's/.*__main__ | //' | tr '\n' ' ')"
done
