#!/bin/bash
# Train 400 (baseline LightOn texts, sub-v23 second texts and QR) with one model and variant.
# Usage: explore/70b/train400.sh <tag> <model> <variant> <max calls>
set -uo pipefail
W=$(cd "$(dirname "$0")/../.." && pwd)
cd "$W"
S=explore/out/submissions/upload_sub-v23
explore/wt_deploy/.venv/bin/python explore/70b/run.py t_$1 --model $2 --variant $3 --text-dir explore/out/fastocr/best400 \
  --second-text-dir $S/second_ocr_train --qr-dir $S/qr_train --ids data/train.csv \
  --base-cache explore/out/robust/cache/baseline --base-cache repo/.cache/apertus ${BASE_EXTRA:-} --max-calls $4 --workers 8 \
  > explore/out/70b/t_$1.log 2>&1
echo "$1: $(grep -h '^counts' explore/out/70b/t_$1.log) $(tail -1 explore/out/70b/t_$1/score.txt)"
