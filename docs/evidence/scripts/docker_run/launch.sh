#!/bin/bash
# Usage: launch.sh [flavor] [timeout]: runs the image built by the private Space on the 400 train PDFs in one HF job.
# PDFs, records and the outputs go through the private dataset; prints the job id.
set -euo pipefail
FLAVOR=${1:-a100-large}
TIMEOUT=${2:-34m}
DATASET=${HF_USER:?}/invoice-ocr-bench
SPACE=${HF_USER:?}/invoice-pipeline-image
TRAIN_PDFS=jobs/train-20261204-182138/pdfs
HERE=$(cd "$(dirname "$0")" && pwd)
WORKSPACE=$(cd "$HERE/../.." && pwd)
NAME=docker-$(date +%Y%m%d-%H%M%S)

private() { hf "$1" info "$2" --format json | python3 -c 'import json, sys; sys.exit(not json.load(sys.stdin)["private"])'; }
private datasets "$DATASET" || { echo "$DATASET is not private" >&2; exit 1; }
private spaces "$SPACE" || { echo "$SPACE is not private" >&2; exit 1; }

hf upload "$DATASET" "$WORKSPACE/data/elsinore.sqlite" "jobs/$NAME/elsinore.sqlite" --repo-type dataset --format quiet >/dev/null

# The shell may export a stale key; the values in .env are current.
eval "$(cd "$WORKSPACE" && uv run python -c "
from dotenv import dotenv_values; import shlex
v = dotenv_values('.env')
for k in ('LLM_NAME', 'LLM_BASE_URL', 'LLM_API_KEY'): print(f'export {k}={shlex.quote(v[k])}')")"

JOB=$(hf jobs run --detach --quiet --flavor "$FLAVOR" --timeout "$TIMEOUT" --name "$NAME" \
  --secrets HF_TOKEN --secrets LLM_NAME --secrets LLM_BASE_URL --secrets LLM_API_KEY \
  "hf.co/spaces/$SPACE" bash -c "
mkdir -p /pdfs /records /out /cache /work \$HF_HOME
hf download $DATASET --repo-type dataset --include '$TRAIN_PDFS/*' --include 'jobs/$NAME/elsinore.sqlite' --local-dir /work/dl --format quiet >/dev/null
mv /work/dl/$TRAIN_PDFS/*.pdf /pdfs/ && mv /work/dl/jobs/$NAME/elsinore.sqlite /records/
echo pdfs=\$(ls /pdfs | wc -l) gpu=\$(nvidia-smi --query-gpu=name --format=csv,noheader)
bash /app/src/invoice_pipeline/docker_predict.sh 2>&1 | tee /out/job.log
status=\${PIPESTATUS[0]}
hf upload $DATASET /out jobs/$NAME/out --repo-type dataset --format quiet
exit \$status")
echo "$NAME $JOB $FLAVOR docker image from private Space $SPACE" | tee -a "$WORKSPACE/explore/timing/jobs.txt"
