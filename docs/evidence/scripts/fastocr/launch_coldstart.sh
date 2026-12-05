#!/bin/bash
# Usage: [FLAVOR=..] launch_coldstart.sh <mode>: starts one HF Job running coldstart_job.sh with the committed worktree code.
set -euo pipefail
DATASET=${HF_USER:?}/invoice-ocr-bench BUCKET=${HF_USER:?}/fastocr-cache
MODE=$1
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=coldstart-$MODE-$(date +%H%M%S)
uvx -q --with huggingface_hub python -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().dataset_info('$DATASET').private)" \
  || { echo "$DATASET is not private" >&2; exit 1; }
hf buckets info "$BUCKET" | grep -q '"private": true' || { echo "$BUCKET is not private" >&2; exit 1; }
STAGE=$(mktemp -d -p /tmp/claude-1000/s/623872998913/scratchpad)
git -C "$HERE/../wt_fastocr" archive HEAD src pyproject.toml | tar x -C "$STAGE"
cp "$HERE/coldstart_job.sh" "$STAGE/"
tar czf "$STAGE/code.tar.gz" -C "$STAGE" --exclude __pycache__ src pyproject.toml coldstart_job.sh
hf upload "$DATASET" "$STAGE/code.tar.gz" "jobs/$NAME/code.tar.gz" --repo-type dataset --format quiet >/dev/null
VOLUME=(); [ "$MODE" = bucket ] && VOLUME=(-v "hf://buckets/$BUCKET:/bucket:rw")
JOB=$(hf jobs run --detach --quiet --flavor "${FLAVOR:-a100-large}" --timeout 40m --secrets HF_TOKEN "${VOLUME[@]}" vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET --repo-type dataset --include 'jobs/$NAME/code.tar.gz' --local-dir /work --format quiet \
   && tar xzf /work/jobs/$NAME/code.tar.gz -C /work && bash /work/coldstart_job.sh $DATASET $NAME $MODE")
echo "coldstart-$MODE $NAME $JOB" | tee -a "$HERE/jobs.txt"
