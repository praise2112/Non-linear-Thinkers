#!/bin/bash
# Usage: [FLAVOR=..] [TIMEOUT=..] [OCR_MODEL=repo@rev] launch.sh <variant> <code: worktree|head> <workers> [ocr.py args...]: starts one HF Job.
set -euo pipefail
DATASET=${HF_USER:?}/invoice-ocr-bench
VARIANT=$1 CODE=$2 WORKERS=$3
shift 3
HERE=$(cd "$(dirname "$0")" && pwd)
WT=$HERE/../wt_fastocr
NAME=fastocr-$VARIANT-$(date +%H%M%S)
hf datasets info "$DATASET" --format json | python3 -c 'import json, sys; sys.exit(not json.load(sys.stdin)["private"])' \
  || { echo "$DATASET is not private" >&2; exit 1; }
STAGE=$(mktemp -d -p /tmp/claude-1000/s/623872998913/scratchpad)
if [ "$CODE" = head ]; then git -C "$WT" archive HEAD src pyproject.toml | tar x -C "$STAGE"; else cp -r "$WT/src" "$WT/pyproject.toml" "$STAGE/"; fi
cp "$HERE/job.sh" "$STAGE/"
if [ -n "${OCR_MODEL:-}" ]; then  # repo@revision of another checkpoint to serve instead
  sed -i -e "s|^MODEL = .*|MODEL = \"${OCR_MODEL%@*}\"|" -e "s|^REVISION = .*|REVISION = \"${OCR_MODEL#*@}\"|" "$STAGE/src/invoice_pipeline/ocr.py"
  grep -E "^(MODEL|REVISION) =" "$STAGE/src/invoice_pipeline/ocr.py"
fi
tar czf "$STAGE/code.tar.gz" -C "$STAGE" --exclude __pycache__ src pyproject.toml job.sh
hf upload "$DATASET" "$STAGE/code.tar.gz" "jobs/$NAME/code.tar.gz" --repo-type dataset --format quiet >/dev/null
ARGS=""; [ $# -gt 0 ] && ARGS=$(printf " %q" "$@")
JOB=$(hf jobs run --detach --quiet --flavor ${FLAVOR:-a100-large} --timeout ${TIMEOUT:-40m} --secrets HF_TOKEN vllm/vllm-openai:v0.34.0 bash -c \
  "hf download $DATASET --repo-type dataset --include 'jobs/$NAME/code.tar.gz' --local-dir /work --format quiet \
   && tar xzf /work/jobs/$NAME/code.tar.gz -C /work && bash /work/job.sh $DATASET $NAME $WORKERS $ARGS")
echo "$VARIANT $NAME $JOB" | tee -a "$HERE/jobs.txt"
