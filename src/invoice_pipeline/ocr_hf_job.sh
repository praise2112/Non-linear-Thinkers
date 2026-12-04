#!/bin/bash
# Runs inside the Hugging Face Job that ocr_hf.sh starts: LightOnOCR and PP-OCRv6 run concurrently on one GPU.
# Usage: ocr_hf_job.sh <private HF dataset> <job name>; the texts go back to jobs/<name>/out/.
set -uo pipefail
DATASET=$1 NAME=$2
WORK=/work/jobs/$NAME
OUT=$WORK/out
mkdir -p "$OUT"
cd /work && pip install -q pymupdf==1.27.2.3 httpx pillow zxing-cpp==3.2.1
hf download "$DATASET" --repo-type dataset --include "jobs/$NAME/pdfs/*" --local-dir /work
pages=$(python3 -c "import pymupdf, pathlib; print(sum(len(pymupdf.open(p)) for p in pathlib.Path('$WORK/pdfs').glob('*.pdf')))")
echo "pdfs=$(ls "$WORK/pdfs" | wc -l) pages=$pages gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader)" | tee "$OUT/timings.txt"

PYTHONPATH=src python3 -m invoice_pipeline.pdf_qr --pdf-dir "$WORK/pdfs" --out-dir "$OUT/second_ocr" &
qr_pid=$!

(
SECONDS=0
OCR_GPU_MEMORY_UTILIZATION=0.65 PYTHONPATH=src python3 -m invoice_pipeline.ocr --pdf-dir "$WORK/pdfs" --out-dir "$OUT/ocr" --workers 32 2>&1 | tee "$OUT/ocr.log"
ocr_status=${PIPESTATUS[0]}
echo "ocr_seconds=$SECONDS" >> "$OUT/timings.txt"
exit "$ocr_status"
) &
lighton_pid=$!

SECONDS=0
pip install -q uv && uv venv -q --seed /work/paddle \
  && /work/paddle/bin/pip install -q paddlepaddle-gpu==3.2.2 -i https://www.paddlepaddle.org.cn/packages/stable/cu126/ \
  && /work/paddle/bin/pip install -q paddleocr==3.7.0 pymupdf==1.27.2.3 httpx pillow numpy
install_status=$?
echo "second_ocr_install_seconds=$SECONDS" | tee -a "$OUT/timings.txt"
if (( install_status != 0 )); then
  wait "$lighton_pid"
  exit "$install_status"
fi
SECONDS=0
PYTHONPATH=src /work/paddle/bin/python -m invoice_pipeline.second_ocr --device gpu --workers 1 \
  --pdf-dir "$WORK/pdfs" --out-dir "$OUT/second_ocr" 2>&1 | tee "$OUT/second_ocr.log"
second_status=${PIPESTATUS[0]}
echo "second_ocr_seconds=$SECONDS" | tee -a "$OUT/timings.txt"

wait "$lighton_pid"
ocr_status=$?
wait "$qr_pid"
qr_status=$?
hf upload "$DATASET" "$OUT" "jobs/$NAME/out" --repo-type dataset
upload_status=$?
exit $(( ocr_status || second_status || qr_status || upload_status ))
