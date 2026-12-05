#!/bin/bash
# Runs inside the HF job: the final ocr_hf_job.sh on the 400 train PDFs, with GPU memory sampled each second.
# Usage: verify_job.sh <dataset> <job name>
set -uo pipefail
DATASET=$1 NAME=$2
B=/work/jobs/$NAME/bench
mkdir -p "$B" "/work/jobs/$NAME/pdfs"
cd /work
echo "$(date +%s) start" > "$B/timings.txt"
(while true; do echo "$(date +%s) $(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits)"; sleep 1; done) > "$B/smi.txt" &
hf download "$DATASET" --repo-type dataset --include "jobs/train-20261204-182138/pdfs/*" --local-dir /work/dl --format quiet
cp /work/dl/jobs/train-20261204-182138/pdfs/*.pdf "/work/jobs/$NAME/pdfs/"
echo "$(date +%s) job script start" >> "$B/timings.txt"
bash /work/src/invoice_pipeline/ocr_hf_job.sh "$DATASET" "$NAME" > "$B/job.log" 2>&1
echo "$(date +%s) job script status=$?" >> "$B/timings.txt"
hf upload "$DATASET" "$B" "jobs/$NAME/bench" --repo-type dataset --format quiet
