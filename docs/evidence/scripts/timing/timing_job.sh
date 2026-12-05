#!/bin/bash
# Runs inside the HF job: start the OCR server and restore the PP-OCRv6 venv side by side, then timing.py.
# The driver stops DEADLINE seconds after this script starts, so the upload fits the job timeout.
# Usage: timing_job.sh <dataset> <job name> <pdf dir>
set -uo pipefail
DATASET=$1 NAME=$2 PDFS=$3
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=/work/jobs/$NAME/out
DEADLINE=${DEADLINE:-330}
mkdir -p "$OUT"
export PYTHONPATH=$HERE/src:$HERE
export TRITON_CACHE_DIR=/work/triton_cache
GPU=$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)
echo "gpu=$GPU cpus=$(nproc)" | tee "$OUT/timings.txt"

PADDLE_TAR=paddle_env/vllm-v0.34.0_paddle-gpu-3.2.2-cu126_paddleocr-3.7.0.tar.zst
(started=$SECONDS \
  && { apt-get update -qq >/dev/null && apt-get install -y -qq zstd >/dev/null & } \
  && hf download "$DATASET" "$PADDLE_TAR" --repo-type dataset --local-dir /work/cache --format quiet \
  && wait \
  && zstd -dc "/work/cache/$PADDLE_TAR" | tar -C / -xf - \
  && echo "paddle_restore_seconds=$((SECONDS - started))" \
  && touch /work/paddle.ready || touch /work/paddle.failed) > "$OUT/paddle_install.log" 2>&1 &

pip install -q pymupdf==1.27.2.3 "pandas>=2.3,<3" "dateparser>=1.2" python-dotenv zxing-cpp==3.2.1 \
  > "$OUT/pip.log" 2>&1

cache_tar=triton_cache/$(echo "$GPU" | tr ' ' _).tar
mkdir -p "$TRITON_CACHE_DIR"
hf download "$DATASET" --repo-type dataset --include "$cache_tar" --local-dir /work/cache --format quiet >/dev/null
[ -f "/work/cache/$cache_tar" ] && tar xf "/work/cache/$cache_tar" -C "$TRITON_CACHE_DIR" \
  && echo "triton_cache=$cache_tar" | tee -a "$OUT/timings.txt"

mapfile -d '' command < <(python3 -c 'import sys, invoice_pipeline.ocr as o; sys.stdout.write("\0".join(["vllm", "serve", o.MODEL, "--host", "127.0.0.1", "--port", str(o.PORT), *o.SERVE_ARGS]) + "\0")')
"${command[@]}" --no-enable-prefix-caching --mm-processor-cache-gb 0 --max-num-batched-tokens 16384 \
  > "$OUT/vllm.log" 2>&1 &
SERVER_PID=$!
echo "server_started_at=$SECONDS" | tee -a "$OUT/timings.txt"

python3 -c 'import time; t = time.perf_counter(); import invoice_pipeline.__main__, invoice_pipeline.ocr, invoice_pipeline.qr_bill; print(f"pipeline_import_seconds={time.perf_counter() - t:.2f}")' \
  | tee -a "$OUT/timings.txt"

echo "driver_started_at=$SECONDS" | tee -a "$OUT/timings.txt"
timeout $((DEADLINE - SECONDS)) python3 "$HERE/timing.py" --pdf-dir "$PDFS" --warmup-ids "$HERE/warmup_ids.txt" \
  --timed-ids "$HERE/timed_ids.txt" --records "$HERE/data/elsinore.sqlite" --out "$OUT" \
  --server-pid "$SERVER_PID" --paddle-wait $((DEADLINE - 150 - SECONDS)) --paddle-python /work/paddle/bin/python \
  --paddle-ready /work/paddle.ready --paddle-worker "$HERE/paddle_worker.py" \
  2>&1 | tee "$OUT/timing.log"
echo "driver_status=${PIPESTATUS[0]} driver_ended_at=$SECONDS" | tee -a "$OUT/timings.txt"
grep -E 'Mean acceptance length' "$OUT/vllm.log" | tail -3
kill "$SERVER_PID"
hf upload "$DATASET" "$OUT" "jobs/$NAME/out" --repo-type dataset --format quiet
