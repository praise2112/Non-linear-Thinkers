#!/bin/bash
# Usage: launch_ocr.sh <variant> <flavor> <model repo> <revision>: one HF Job that OCRs the 400 train PDFs with that checkpoint.
set -euo pipefail
DATASET=${HF_USER:?}/invoice-ocr-bench
VARIANT=$1 FLAVOR=$2 MODEL=$3 REV=$4
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=quant-ocr-$VARIANT-$(date +%H%M%S)
private() { uvx -q --with huggingface_hub python -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().$1('$2').private)"; }
private dataset_info "$DATASET" && private model_info "$MODEL" || { echo "a repo is not private" >&2; exit 1; }
STAGE=$(mktemp -d -p /tmp/claude-1000/s/623872998913/scratchpad)
tar czf "$STAGE/code.tar.gz" -C "$HERE" --exclude __pycache__ ocr_run.sh ocr_src
hf upload "$DATASET" "$STAGE/code.tar.gz" "jobs/$NAME/code.tar.gz" --repo-type dataset --format quiet >/dev/null
OUT=/work/jobs/$NAME/out
JOB=$(hf jobs run --detach --quiet --flavor "$FLAVOR" --timeout ${TIMEOUT:-25m} --secrets HF_TOKEN vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET --repo-type dataset --include 'jobs/$NAME/code.tar.gz' --local-dir /work --format quiet \
   && tar xzf /work/jobs/$NAME/code.tar.gz -C /work && pip install -q pymupdf==1.27.2.3 httpx pillow \
   && hf download $DATASET --repo-type dataset --include 'jobs/train-20261204-182138/pdfs/*' --local-dir /work/dl --format quiet \
   && bash /work/ocr_run.sh /work/dl/jobs/train-20261204-182138/pdfs $OUT $MODEL $REV; \
   hf upload $DATASET $OUT jobs/$NAME/out --repo-type dataset --format quiet")
echo "$VARIANT $NAME $JOB $FLAVOR" | tee -a "$HERE/jobs.txt"
