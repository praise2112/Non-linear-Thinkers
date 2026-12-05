#!/bin/bash
# Replay a variant on every robustness input set and OCR rerun with 0 gateway calls (robust caches only).
# Usage: explore/70b/replay_robust.sh <variant>
set -uo pipefail
W=$(cd "$(dirname "$0")/../.." && pwd)
cd "$W"
PY=explore/wt_deploy/.venv/bin/python
S=explore/out/submissions/upload_sub-v23
J=explore/out/fastocr/jobs
declare -A OCR=(
  [ocr_a100_base]=$J/fastocr-base-204243/jobs/fastocr-base-204243/out/ocr
  [ocr_a100_retry]=$J/fastocr-conc64_tuned_retry-211640/jobs/fastocr-conc64_tuned_retry-211640/out/ocr
  [ocr_a100_spec]=explore/out/spec/dl/jobs/spec-235708/out/spec400
  [ocr_h200]=$J/fastocr-h200_bf16-214127/jobs/fastocr-h200_bf16-214127/out/ocr
)
for name in inject inject_name inject_exposed fraud_iban_digit fraud_iban_valid fraud_total fraud_uid fraud_paid_number fraud_blacklist_iban; do
  I=explore/out/robust/inputs/$name
  rm -rf explore/out/70b/cache/r_$1_$name
  $PY explore/70b/run.py r_$1_$name --variant $1 --text-dir $I/text --second-text-dir $I/second --qr-dir $I/qr \
    --ids $I/ids.csv --base-cache explore/out/robust/cache/$name --max-calls 0 > explore/out/70b/r_$1_$name.log 2>&1
  echo "$name $(grep -c CallCap explore/out/70b/r_$1_$name.log) misses; $(diff <(cut -d, -f1 explore/out/robust/$name/pred.csv; awk -F, '{print $NF}' explore/out/robust/$name/pred.csv) <(cut -d, -f1 explore/out/70b/r_$1_$name/pred.csv; awk -F, '{print $NF}' explore/out/70b/r_$1_$name/pred.csv) | grep -c '^>') decision lines differ; $(grep -o '"skipped_totals": [0-9]*' explore/out/70b/r_$1_$name.log)"
done
for name in "${!OCR[@]}"; do
  rm -rf explore/out/70b/cache/r_$1_$name
  $PY explore/70b/run.py r_$1_$name --variant $1 --text-dir ${OCR[$name]} --second-text-dir $S/second_ocr_train \
    --qr-dir $S/qr_train --ids data/train.csv --base-cache explore/out/robust/cache/$name --max-calls 0 > explore/out/70b/r_$1_$name.log 2>&1
  echo "$name $(grep -c CallCap explore/out/70b/r_$1_$name.log) misses; $(cmp -s explore/out/robust/$name/pred.csv explore/out/70b/r_$1_$name/pred.csv && echo same-csv || echo csv-differs); $(grep -o '"skipped_totals": [0-9]*' explore/out/70b/r_$1_$name.log); $(tail -1 explore/out/70b/r_$1_$name/score.txt)"
done
