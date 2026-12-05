#!/bin/bash
# Runs inside an HF Job: job.sh <dataset> <job name> <workers> [ocr.py args...]
# OCRs the 400 train PDFs of the repo-path run, samples GPU memory, uploads texts and logs to jobs/<name>/out.
set -uo pipefail
DATASET=$1 NAME=$2 WORKERS=$3
shift 3
OUT=/work/jobs/$NAME/out
mkdir -p "$OUT"
cd /work && pip install -q pymupdf==1.27.2.3 httpx pillow
hf download "$DATASET" --repo-type dataset --include "jobs/train-20261204-182138/pdfs/*" --local-dir /work/dl --format quiet
PDFS=/work/dl/jobs/train-20261204-182138/pdfs
pages=$(python3 -c "import pymupdf, pathlib; print(sum(len(pymupdf.open(p)) for p in pathlib.Path('$PDFS').glob('*.pdf')))")
echo "pdfs=$(ls $PDFS | wc -l) pages=$pages gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader) cpus=$(nproc) args=$*" | tee "$OUT/timings.txt"
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits -l 1 > "$OUT/smi.csv" &
smi_pid=$!
SECONDS=0
(until curl -sf http://127.0.0.1:8017/health >/dev/null; do sleep 1; done; echo "ready_seconds=$SECONDS" >> "$OUT/timings.txt") &
PYTHONPATH=src python3 -m invoice_pipeline.ocr --pdf-dir "$PDFS" --out-dir "$OUT/ocr" --workers "$WORKERS" "$@" 2>&1 | tee "$OUT/ocr.log"
status=${PIPESTATUS[0]}
echo "ocr_seconds=$SECONDS" | tee -a "$OUT/timings.txt"
kill $smi_pid
hf upload "$DATASET" "$OUT" "jobs/$NAME/out" --repo-type dataset --format quiet
exit $status
