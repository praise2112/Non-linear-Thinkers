#!/bin/bash
# Usage: launch.sh: one a100-large HF job running bench_job.sh on the 400 train PDFs with the wt_batch code.
set -euo pipefail
DATASET=${HF_USER:?}/invoice-ocr-bench
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=fastbatch-$(date +%H%M%S)
private() { uvx -q --with huggingface_hub python -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().dataset_info('$DATASET').private)"; }
private || { echo "$DATASET is not private" >&2; exit 1; }
STAGE=$(mktemp -d -p /tmp/claude-1000/s/623872998913/scratchpad)
mkdir -p "$STAGE/code/fast_batch"
cp -r "$HERE/../wt_batch/src" "$STAGE/code/src"
cp "$HERE/bench_job.sh" "$HERE/paddle_rec_batch.py" "$STAGE/code/fast_batch/"
tar czf "$STAGE/code.tar.gz" -C "$STAGE/code" --exclude __pycache__ .
hf upload "$DATASET" "$STAGE/code.tar.gz" "jobs/$NAME/code.tar.gz" --repo-type dataset --format quiet >/dev/null
JOB=$(hf jobs run --detach --quiet --flavor a100-large --timeout 55m --secrets HF_TOKEN vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET --repo-type dataset --include 'jobs/$NAME/code.tar.gz' --local-dir /work/dl_code --format quiet \
   && tar xzf /work/dl_code/jobs/$NAME/code.tar.gz -C /work && bash /work/fast_batch/bench_job.sh $DATASET $NAME")
echo "$NAME $JOB a100-large fast-batch bench" | tee -a "$HERE/../timing/jobs.txt"
private || { echo "$DATASET became public: make it private now" >&2; exit 1; }
