#!/bin/bash
# Usage: launch.sh: one h200 HF job running timing_job.sh on the deploy worktree's code.
# LLM_NAME, LLM_BASE_URL and LLM_API_KEY go from repo/.env to the job as secrets, never into the dataset.
set -euo pipefail
DATASET=${HF_USER:?}/invoice-ocr-bench
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$HERE/../..
CODE=$HERE/../wt_deploy
PDFS=jobs/train-20261204-182138/pdfs
NAME=timing-$(date +%H%M%S)
private() { uvx -q --with huggingface_hub python -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().dataset_info('$DATASET').private)"; }
private || { echo "$DATASET is not private" >&2; exit 1; }

STAGE=$(mktemp -d -p /tmp/claude-1000/s/623872998913/scratchpad)
mkdir -p "$STAGE/code/data"
cp "$HERE"/{timing_job.sh,timing.py,paddle_worker.py,warmup_ids.txt,timed_ids.txt} "$STAGE/code/"
cp -r "$CODE/src" "$CODE/utils" "$STAGE/code/"
cp "$ROOT/data/elsinore.sqlite" "$STAGE/code/data/"
tar czf "$STAGE/code.tar.gz" -C "$STAGE/code" --exclude __pycache__ .
hf upload "$DATASET" "$STAGE/code.tar.gz" "jobs/$NAME/code.tar.gz" --repo-type dataset --format quiet >/dev/null

files=$(cat "$HERE/warmup_ids.txt" "$HERE/timed_ids.txt" | sed "s|.*|$PDFS/&.pdf|" | tr '\n' ' ')
JOB=$(grep -E '^LLM_(NAME|BASE_URL|API_KEY)=' "$ROOT/repo/.env" | hf jobs run --detach --quiet --flavor h200 \
  --timeout 7m --secrets HF_TOKEN --secrets-file - vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET --repo-type dataset --include 'jobs/$NAME/code.tar.gz' --local-dir /work --format quiet \
   && mkdir -p /work/code && tar xzf /work/jobs/$NAME/code.tar.gz -C /work/code \
   && hf download $DATASET $files --repo-type dataset --local-dir /work/dl --format quiet \
   && bash /work/code/timing_job.sh $DATASET $NAME /work/dl/$PDFS")
echo "$NAME $JOB h200" | tee -a "$HERE/jobs.txt"
private || { echo "$DATASET became public: make it private now" >&2; exit 1; }
