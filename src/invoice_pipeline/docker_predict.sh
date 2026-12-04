#!/bin/bash
# The image's entry point (`make predict-docker`): LightOnOCR, PP-OCRv6 on the GPU, the QR codes, then Apertus.
# Reads /pdfs and /records/elsinore.sqlite, writes /out; /cache keeps OCR texts and Apertus answers.
set -euo pipefail
shopt -s nullglob
pdfs=(/pdfs/*.pdf)
if [ ${#pdfs[@]} -eq 0 ]; then
  echo "no PDF in the mounted folder" >&2
  exit 1
fi
mkdir -p "$HOME"
# Only this folder's invoices go into the submission, though /cache may hold texts of earlier runs.
{ echo id; for pdf in "${pdfs[@]}"; do basename "$pdf" .pdf; done; } > /tmp/ids.csv

SECONDS=0
# Same OCR settings as the HF job; OCR_SERVE_ARGS replaces the three serving flags.
python -m invoice_pipeline.ocr --pdf-dir /pdfs --out-dir /cache/ocr/lighton --workers 64 \
  --serve-args="${OCR_SERVE_ARGS:---no-enable-prefix-caching --mm-processor-cache-gb 0 --max-num-batched-tokens 16384}"
echo "ocr_seconds=$SECONDS"

SECONDS=0
PYTHONPATH=/app/src /opt/paddle/bin/python -m invoice_pipeline.second_ocr --device gpu \
  --pdf-dir /pdfs --out-dir /cache/ocr/paddle
echo "second_ocr_seconds=$SECONDS"

python -m invoice_pipeline.qr_bill --pdf-dir /pdfs --out-dir /cache/qr

SECONDS=0
python -m invoice_pipeline --ids /tmp/ids.csv --text-dir /cache/ocr/lighton \
  --second-text-dir /cache/ocr/paddle --qr-dir /cache/qr --records /records/elsinore.sqlite \
  --cache-dir /cache/apertus --out /out/submission.csv
echo "apertus_seconds=$SECONDS"
