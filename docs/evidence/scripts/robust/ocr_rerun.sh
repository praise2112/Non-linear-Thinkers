#!/bin/bash
# Test 1: the pipeline on the baseline LightOn texts and on four other bf16 LightOn runs of the 400 train PDFs,
# all with the same second texts and QR.
# Usage: explore/robust/ocr_rerun.sh [max gateway calls per run]
set -uo pipefail
W=$(cd "$(dirname "$0")/../.." && pwd)
cd "$W"
J=explore/out/fastocr/jobs
S=explore/out/submissions/upload_sub-v23
declare -A RUNS=(
  [baseline]=explore/out/fastocr/best400
  [ocr_a100_base]=$J/fastocr-base-204243/jobs/fastocr-base-204243/out/ocr
  [ocr_a100_retry]=$J/fastocr-conc64_tuned_retry-211640/jobs/fastocr-conc64_tuned_retry-211640/out/ocr
  [ocr_a100_spec]=explore/out/spec/dl/jobs/spec-235708/out/spec400
  [ocr_h200]=$J/fastocr-h200_bf16-214127/jobs/fastocr-h200_bf16-214127/out/ocr
)
for name in baseline ocr_a100_base ocr_a100_retry ocr_a100_spec ocr_h200; do
  explore/wt_deploy/.venv/bin/python explore/robust/run.py "$name" --text-dir "${RUNS[$name]}" \
    --second-text-dir $S/second_ocr_train --qr-dir $S/qr_train --ids data/train.csv --max-calls "${1:-0}" \
    > "explore/out/robust/$name.log" 2>&1
  tail -5 "explore/out/robust/$name.log"
done
