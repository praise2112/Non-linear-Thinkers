#!/bin/bash
# Runs inside the HF job: PP-OCRv6 alone at several settings, the overlapped ocr_hf_job.sh, LightOnOCR alone,
# then LightOnOCR with VLLM_BATCH_INVARIANT=1 (twice if it starts and time allows).
# Usage: bench_job.sh <dataset> <job name>
set -uo pipefail
DATASET=$1 NAME=$2
B=/work/jobs/$NAME/bench
PDFS=/work/jobs/$NAME/pdfs
FLAGS="--no-enable-prefix-caching --mm-processor-cache-gb 0 --max-num-batched-tokens 16384"
mkdir -p "$B" "$PDFS"
cd /work
JOB_START=$(date +%s)
mark() { echo "$(date +%s) $((  $(date +%s) - JOB_START )) $*" | tee -a "$B/timings.txt"; }
upload() { hf upload "$DATASET" "$B" "jobs/$NAME/bench" --repo-type dataset --format quiet >/dev/null; }
gpu_idle() {  # waits until less than 2 GB of GPU memory is in use
  for _ in $(seq 120); do
    [ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)" -lt 2000 ] && return
    sleep 1
  done
}
mark "gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader) nproc=$(nproc) cpu.max=$(cat /sys/fs/cgroup/cpu.max 2>/dev/null)"
(while true; do echo "$(date +%s) $(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits)"; sleep 1; done) > "$B/smi.txt" &

pip install -q pymupdf==1.27.2.3 httpx pillow zxing-cpp==3.2.1
hf download "$DATASET" --repo-type dataset --include "jobs/train-20261204-182138/pdfs/*" --local-dir /work/dl --format quiet
cp /work/dl/jobs/train-20261204-182138/pdfs/*.pdf "$PDFS/"
PADDLE_ENV=paddle_env/vllm-v0.34.0_paddle-gpu-3.2.2-cu126_paddleocr-3.7.0.tar.zst
apt-get update -qq && apt-get install -y -qq zstd > /dev/null
hf download "$DATASET" "$PADDLE_ENV" --repo-type dataset --local-dir /work/cache --format quiet
zstd -dc "/work/cache/$PADDLE_ENV" | tar -C / -xf -
mark "setup done pdfs=$(ls "$PDFS" | wc -l)"

paddle() {  # paddle <tag> <workers> [recognition batch size]
  local started=$SECONDS status
  mark "paddle_$1 start"
  if [ -n "${3:-}" ]; then
    PYTHONPATH=src /work/paddle/bin/python /work/fast_batch/paddle_rec_batch.py "$3" --device gpu --workers "$2" \
      --pdf-dir "$PDFS" --out-dir "$B/paddle_$1" > "$B/paddle_$1.log" 2>&1
  else
    PYTHONPATH=src /work/paddle/bin/python -m invoice_pipeline.second_ocr --device gpu --workers "$2" \
      --pdf-dir "$PDFS" --out-dir "$B/paddle_$1" > "$B/paddle_$1.log" 2>&1
  fi
  status=$?
  mark "paddle_$1 status=$status seconds=$((SECONDS - started))"
}
mkdir -p /work/warm && cp $(ls "$PDFS"/*.pdf | head -8) /work/warm/
PYTHONPATH=src /work/paddle/bin/python -m invoice_pipeline.second_ocr --device gpu --workers 4 --pdf-dir /work/warm \
  --out-dir /work/warm_out > "$B/paddle_warmup.log" 2>&1
mark "paddle warm-up done"
paddle w4 4
paddle w2 2
paddle w8 8
paddle w4_rec16 4 16
upload

gpu_idle
mark "overlapped start"
bash /work/src/invoice_pipeline/ocr_hf_job.sh "$DATASET" "$NAME" > "$B/overlapped.log" 2>&1
mark "overlapped status=$?"
upload

lighton() {  # lighton <tag> [timeout seconds]; LightOnOCR alone on the 400, with its own fresh server
  local started=$SECONDS pid
  gpu_idle
  mark "$1 start"
  PYTHONPATH=src timeout "${2:-1200}" python3 -m invoice_pipeline.ocr --pdf-dir "$PDFS" --out-dir "$B/$1" --workers 64 \
    --serve-args="$FLAGS" > "$B/$1.log" 2>&1 &
  pid=$!
  until curl -sf http://127.0.0.1:8017/health > /dev/null || ! kill -0 "$pid" 2>/dev/null; do sleep 1; done
  mark "$1 ready_seconds=$((SECONDS - started))"
  wait "$pid"
  mark "$1 status=$? seconds=$((SECONDS - started)) texts=$(ls "$B/$1" 2>/dev/null | grep -c '\.txt$')"
}
export TRITON_CACHE_DIR=/work/triton_cache
lighton lighton_alone
upload

export VLLM_BATCH_INVARIANT=1
lighton bi_run1 $(( 53 * 60 - ($(date +%s) - JOB_START) ))
upload
if [ "$(ls "$B/bi_run1" 2>/dev/null | grep -c '\.txt$')" -eq 400 ] && (( $(date +%s) - JOB_START < 40 * 60 )); then
  lighton bi_run2 $(( 53 * 60 - ($(date +%s) - JOB_START) ))
  upload
fi
mark "bench done"
upload
