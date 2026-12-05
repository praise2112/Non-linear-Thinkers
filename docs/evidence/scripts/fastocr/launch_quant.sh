#!/bin/bash
# Usage: launch_quant.sh <mode> <private model repo> [samples]: starts one a100 HF Job running quant_job.sh.
set -euo pipefail
DATASET=${HF_USER:?}/invoice-ocr-bench
MODE=$1 REPO=$2 SAMPLES=${3:-128}
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=quant-$MODE-$(date +%H%M%S)
private() { uvx -q --with huggingface_hub python -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().$1('$2').private)"; }
private dataset_info "$DATASET" && private model_info "$REPO" || { echo "a repo is not private" >&2; exit 1; }
STAGE=$(mktemp -d -p /tmp/claude-1000/s/623872998913/scratchpad)
cp "$HERE/quantize.py" "$HERE/quant_job.sh" "$STAGE/"
tar czf "$STAGE/code.tar.gz" -C "$STAGE" quantize.py quant_job.sh
hf upload "$DATASET" "$STAGE/code.tar.gz" "jobs/$NAME/code.tar.gz" --repo-type dataset --format quiet >/dev/null
JOB=$(hf jobs run --detach --quiet --flavor a100-large --timeout 90m --secrets HF_TOKEN vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET --repo-type dataset --include 'jobs/$NAME/code.tar.gz' --local-dir /work --format quiet \
   && tar xzf /work/jobs/$NAME/code.tar.gz -C /work && bash /work/quant_job.sh $DATASET $NAME $MODE $REPO $SAMPLES; \
   hf upload $DATASET /work/jobs/$NAME/out jobs/$NAME/out --repo-type dataset --format quiet")
echo "quant-$MODE $NAME $JOB" | tee -a "$HERE/jobs.txt"
