#!/bin/bash
# Usage: explore/ablate.sh <variant> : runs explore/ablate.py on train 400 (3 sets) and test, scores train, diffs against v14.
set -euo pipefail
W=$(cd "$(dirname "$0")/.." && pwd)
V=$1
S=$W/explore/out/runs/ablate_$V
P=$W/explore/out/ocr_bakeoff
mkdir -p "$S"
cd "$W/repo"
run() { uv run python ../explore/ablate.py "$V" --text-dir "$1" --ids "$2" --out "$3" --second-text-dir "$4" | tail -1; }
run "$P/lighton4_hf" "$W/explore/out/ocr_bakeoff_bench80.csv" "$S/bench80.csv" "$P/paddle_v6" &
run "$P/heldout_lighton4" "$W/explore/out/heldout120.csv" "$S/heldout119.csv" "$P/paddle_v6_heldout" &
run "$P/fresh_lighton4" "$W/explore/out/fresh201.csv" "$S/fresh201.csv" "$P/paddle_v6_fresh" &
uv run python ../explore/ablate.py "$V" --text-dir "$W/explore/out/ocr_lighton/test4" --out "$S/test.csv" --second-text-dir "$P/paddle_v6_test" | tail -1 &
wait
python3 - "$S" <<'PY'
import csv, sys
S = sys.argv[1]
rows = [r for n in ("bench80", "heldout119", "fresh201") for r in csv.DictReader(open(f"{S}/{n}.csv"))]
with open(f"{S}/train400.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
PY
echo "train400: $(make -s score PREDICTIONS="$S/train400.csv" ONLY_SUBMITTED=true 2>&1 | grep -E 'Leaderboard|Extraction score|Classification score' | sed 's/.*| //' | tr '\n' ' ')"
for n in train400 test; do
  python3 ../explore/compare_runs.py "$W/explore/out/runs/v14/$n.csv" "$S/$n.csv" > "$S/$n.diff.txt"
  echo "$n vs v14: decisions $(grep -c '^decision' "$S/$n.diff.txt" || true), fields $(grep -c '^  field' "$S/$n.diff.txt" || true)"
done
