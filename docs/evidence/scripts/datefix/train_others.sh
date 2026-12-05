#!/bin/bash
# Train 400 on the four other OCR text sets, each from a fresh copy of its robustness cache; new prompts reuse the baseline run's answers.
set -uo pipefail
cd "$(dirname "$0")/../.."
J=explore/out/fastocr/jobs
S=explore/out/submissions/upload_sub-v23
declare -A RUNS=(
  [ocr_a100_base]=$J/fastocr-base-204243/jobs/fastocr-base-204243/out/ocr
  [ocr_a100_retry]=$J/fastocr-conc64_tuned_retry-211640/jobs/fastocr-conc64_tuned_retry-211640/out/ocr
  [ocr_a100_spec]=explore/out/spec/dl/jobs/spec-235708/out/spec400
  [ocr_h200]=$J/fastocr-h200_bf16-214127/jobs/fastocr-h200_bf16-214127/out/ocr
)
for name in "${!RUNS[@]}"; do
  explore/wt_datefix/.venv/bin/python explore/datefix/run.py "train_$name" --cache-src explore/out/robust/cache/$name \
    --reuse explore/out/datefix/cache/train_baseline --text-dir "${RUNS[$name]}" --second-text-dir $S/second_ocr_train \
    --qr-dir $S/qr_train --ids data/train.csv --max-calls 300 --score > "explore/out/datefix/train_$name.log" 2>&1 &
done
wait
