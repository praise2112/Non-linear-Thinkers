#!/bin/bash
# Usage: ocr_hf.sh <private HF dataset> <pdf dir> <ocr dir> <second ocr dir> <qr dir> [flavor]
# Runs both OCR steps and the QR decoding of this checkout in one Hugging Face Job on one GPU, then downloads them.
set -euo pipefail
DATASET=$1 PDF_DIR=$2 OCR_DIR=$3 SECOND_OCR_DIR=$4 QR_DIR=$5 FLAVOR=${6:-h200}
NAME=$(basename "$OCR_DIR")-$(date +%Y%m%d-%H%M%S)

private() { hf datasets info "$DATASET" --format json | python3 -c 'import json, sys; sys.exit(not json.load(sys.stdin)["private"])'; }
private || { echo "$DATASET is not private: the invoices must not be uploaded to it" >&2; exit 1; }

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
tar czf "$STAGE/code.tar.gz" --exclude __pycache__ src pyproject.toml
hf upload "$DATASET" "$STAGE/code.tar.gz" "jobs/$NAME/code.tar.gz" --repo-type dataset --format quiet
hf upload "$DATASET" "$PDF_DIR" "jobs/$NAME/pdfs" --repo-type dataset --include "*.pdf" --format quiet

JOB=$(hf jobs run --detach --quiet --flavor "$FLAVOR" --secrets HF_TOKEN vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET --repo-type dataset --include 'jobs/$NAME/code.tar.gz' --local-dir /work \
   && tar xzf /work/jobs/$NAME/code.tar.gz -C /work && bash /work/src/invoice_pipeline/ocr_hf_job.sh $DATASET $NAME")
echo "job $JOB: OCR of $PDF_DIR on $FLAVOR"
hf jobs wait "$JOB"

hf download "$DATASET" --repo-type dataset --include "jobs/$NAME/out/*" --local-dir "$STAGE" --format quiet >/dev/null
mkdir -p "$OCR_DIR" "$SECOND_OCR_DIR" "$QR_DIR"
cp "$STAGE/jobs/$NAME/out/ocr/"*.txt "$OCR_DIR/"
cp "$STAGE/jobs/$NAME/out/second_ocr/"*.txt "$SECOND_OCR_DIR/"
cp "$STAGE/jobs/$NAME/out/qr/"*.json "$QR_DIR/"
cat "$STAGE/jobs/$NAME/out/timings.txt"
private || { echo "$DATASET became public: make it private now" >&2; exit 1; }
