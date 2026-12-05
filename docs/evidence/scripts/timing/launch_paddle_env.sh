#!/bin/bash
# Usage: launch_paddle_env.sh: one cpu-upgrade HF job that builds the PP-OCRv6 venv and uploads it as a tarball.
set -euo pipefail
DATASET=${HF_USER:?}/invoice-ocr-bench
TARGET=paddle_env/vllm-v0.34.0_paddle-gpu-3.2.2-cu126_paddleocr-3.7.0.tar.zst
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=paddle-env-$(date +%H%M%S)
private() { uvx -q --with huggingface_hub python -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().dataset_info('$DATASET').private)"; }
private || { echo "$DATASET is not private" >&2; exit 1; }
hf upload "$DATASET" "$HERE/paddle_env_job.sh" "jobs/$NAME/paddle_env_job.sh" --repo-type dataset --format quiet >/dev/null
JOB=$(hf jobs run --detach --quiet --flavor cpu-upgrade --timeout 45m --secrets HF_TOKEN vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET jobs/$NAME/paddle_env_job.sh --repo-type dataset --local-dir /work --format quiet \
   && bash /work/jobs/$NAME/paddle_env_job.sh $DATASET $TARGET")
echo "$NAME $JOB cpu-upgrade" | tee -a "$HERE/jobs.txt"
private || { echo "$DATASET became public: make it private now" >&2; exit 1; }
