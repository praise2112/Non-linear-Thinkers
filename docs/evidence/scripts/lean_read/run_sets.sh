#!/bin/bash
# Usage: run_sets.sh <worktree> <out dir> <ids filter csv or "all"> [test]
# Runs the pipeline (instrumented) on the train sets, filtered to the ids in the filter, with PP-OCRv6 second text.
set -euo pipefail
WT=$1; OUT=$2; FILTER=$3; TEST=${4:-}
W=${WORKSPACE:?}
P=$W/explore/out/ocr_bakeoff
S=/tmp/claude-1000/s/623872998913/scratchpad
mkdir -p "$OUT"
export CALL_LOG=$OUT/calls.jsonl
cd "$WT"
sub() { # set ids csv -> filtered csv
  python3 - "$1" "$FILTER" "$OUT/ids_$2.csv" <<'PY'
import csv, sys
ids = [r["id"] for r in csv.DictReader(open(sys.argv[1]))]
if sys.argv[2] != "all":
    keep = {r["id"] for r in csv.DictReader(open(sys.argv[2]))}
    ids = [i for i in ids if i in keep]
with open(sys.argv[3], "w") as f:
    f.write("id\n" + "".join(i + "\n" for i in ids))
print(len(ids))
PY
}
run() { # text dir, set name, second dir
  n=$(sub "$4" "$2")
  if [ "$n" = 0 ]; then return; fi
  uv run python $S/launch.py --text-dir "$1" --ids "$OUT/ids_$2.csv" --out "$OUT/$2.csv" --second-text-dir "$P/$3" 2>&1 | tail -3
}
if [ "$TEST" = test ]; then
  uv run python $S/launch.py --text-dir "$W/explore/out/ocr_lighton/test4" --out "$OUT/test.csv" --second-text-dir "$P/paddle_v6_test" 2>&1 | tail -3
  exit
fi
run "$P/lighton4_hf" bench80 paddle_v6 "$W/explore/out/ocr_bakeoff_bench80.csv" &
run "$P/heldout_lighton4" heldout119 paddle_v6_heldout "$W/explore/out/heldout120.csv" &
run "$P/fresh_lighton4" fresh201 paddle_v6_fresh "$W/explore/out/fresh201.csv" &
wait
python3 - "$OUT" <<'PY'
import csv, sys, os
S = sys.argv[1]
rows = [r for n in ("bench80", "heldout119", "fresh201") if os.path.exists(f"{S}/{n}.csv") for r in csv.DictReader(open(f"{S}/{n}.csv"))]
with open(f"{S}/train.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), "train rows")
PY
make -s score PREDICTIONS="$OUT/train.csv" ONLY_SUBMITTED=true 2>&1 | grep -E 'Leaderboard|Extraction score|Classification score' | sed 's/.*__main__ | //'
