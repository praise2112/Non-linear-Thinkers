#!/bin/bash
# Usage: launch.sh <speculative config JSON>: one a100-large HF job running spec_job.sh on the 400 train PDFs.
set -euo pipefail
DATASET=${HF_USER:?}/invoice-ocr-bench
SPEC=$1
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=spec-$(date +%H%M%S)
uvx -q --with huggingface_hub python -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().dataset_info('$DATASET').private)" \
  || { echo "$DATASET is not private" >&2; exit 1; }
STAGE=$(mktemp -d -p /tmp/claude-1000/s/623872998913/scratchpad)
mkdir -p "$STAGE/code"
cp "$HERE/spec_job.sh" "$HERE/warmup_ids.txt" "$HERE/latency_ids.txt" "$STAGE/code/"
cp -r "$HERE/../wt_spec/src" "$STAGE/code/src"
tar czf "$STAGE/code.tar.gz" -C "$STAGE/code" --exclude __pycache__ .
hf upload "$DATASET" "$STAGE/code.tar.gz" "jobs/$NAME/code.tar.gz" --repo-type dataset --format quiet >/dev/null
JOB=$(hf jobs run --detach --quiet --flavor a100-large --timeout 20m --secrets HF_TOKEN vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET --repo-type dataset --include 'jobs/$NAME/code.tar.gz' --local-dir /work --format quiet \
   && mkdir -p /work/code && tar xzf /work/jobs/$NAME/code.tar.gz -C /work/code && pip install -q pymupdf==1.27.2.3 httpx pillow \
   && hf download $DATASET --repo-type dataset --include 'jobs/train-20261204-182138/pdfs/*' --local-dir /work/dl --format quiet \
   && bash /work/code/spec_job.sh $DATASET $NAME /work/dl/jobs/train-20261204-182138/pdfs '$SPEC'")
echo "$NAME $JOB a100-large $SPEC" | tee -a "$HERE/jobs.txt"
