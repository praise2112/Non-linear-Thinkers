#!/bin/bash
# Usage: launch_quant.sh <calib texts: dataset path, or -> <stage>... : creates the stages' private model repos if missing,
# checks every repo is private, starts one a100 job running quant_job.sh with those stages (e.g. int8+ocr fp8-static).
set -euo pipefail
DATASET=${HF_USER:?}/invoice-ocr-bench
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=quant-all-$(date +%H%M%S)
private() { uvx -q --with huggingface_hub python -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().$1('$2').private)"; }
CALIB_TEXTS=$1
shift
declare -A REPO=([int8]=W8A8-INT8 [fp8-static]=FP8-Static [w8a16-gptq]=W8A16-GPTQ [w4a16-gptq]=W4A16-GPTQ [w4a16-awq]=W4A16-AWQ)
for stage in "$@"; do
  repo=${HF_USER:?}/LightOnOCR-3-4B-${REPO[${stage%+ocr}]}-invoices
  hf repos create "$repo" --repo-type model --private --exist-ok >/dev/null
  private model_info "$repo" || { echo "$repo is not private" >&2; exit 1; }
done
private dataset_info "$DATASET" || { echo "$DATASET is not private" >&2; exit 1; }
STAGE=$(mktemp -d -p /tmp/claude-1000/s/623872998913/scratchpad)
tar czf "$STAGE/code.tar.gz" -C "$HERE" --exclude __pycache__ quantize.py calib_pages.py quant_job.sh ocr_run.sh ocr_src
hf upload "$DATASET" "$STAGE/code.tar.gz" "jobs/$NAME/code.tar.gz" --repo-type dataset --format quiet >/dev/null
JOB=$(hf jobs run --detach --quiet --flavor a100-large --timeout ${TIMEOUT:-110m} --secrets HF_TOKEN vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET --repo-type dataset --include 'jobs/$NAME/code.tar.gz' --local-dir /work --format quiet \
   && tar xzf /work/jobs/$NAME/code.tar.gz -C /work && bash /work/quant_job.sh $DATASET $NAME $CALIB_TEXTS $*")
echo "quant-all $NAME $JOB a100-large" | tee -a "$HERE/jobs.txt"
