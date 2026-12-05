#!/bin/bash
# Runs inside an HF Job: coldstart_job.sh <dataset> <job name> <mode>. Times LightOnOCR server start-up through ocr.py on one PDF.
# volume:  Docker image layout (weights and caches under one /models dir): cold start, then warm start; saves the compile caches.
# restore: fetch the saved compile caches, then start (weights download from the Hub).
# baked:   weights on disk before the clock (start 1, cold compile), then saved caches restored too (start 2, offline).
# triton:  cold start, saves the Triton cache as triton_cache/<GPU>.tar for ocr_hf_job.sh, then a warm start.
# bucket:  compile caches on the HF bucket mounted at /bucket: two starts.
set -uo pipefail
DATASET=$1 NAME=$2 MODE=$3
OUT=/work/jobs/$NAME/out
CACHES=coldstart/$(nvidia-smi --query-gpu=name --format=csv,noheader | tr -c 'A-Za-z0-9\n' _)/compile_caches.tar
mkdir -p "$OUT" /work/one
cd /work && pip install -q pymupdf==1.27.2.3 httpx pillow
hf download "$DATASET" --repo-type dataset --include "jobs/train-20261204-182138/pdfs/doc-0cf919e83d23.pdf" --local-dir /work/dl --format quiet
cp /work/dl/jobs/train-20261204-182138/pdfs/*.pdf /work/one/
echo "gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader) cpus=$(nproc) mode=$MODE caches=$CACHES" | tee "$OUT/timings.txt"
export HF_HOME=/models/huggingface

start() {  # start <label> <compile cache root>
  local label=$1
  export VLLM_CACHE_ROOT=$2/vllm HOME=$2/home
  mkdir -p "$HOME"
  SECONDS=0
  (until curl -sf http://127.0.0.1:8017/health >/dev/null; do sleep 0.5; done; echo "$label ready_seconds=$SECONDS" >> "$OUT/timings.txt") &
  local poller=$!
  PYTHONPATH=src python3 -m invoice_pipeline.ocr --pdf-dir /work/one --out-dir "/work/ocr_$label" --workers 1 \
    --vllm-args="--no-enable-prefix-caching --mm-processor-cache-gb 0 --max-num-batched-tokens 16384" > "$OUT/$label.ocr.log" 2>&1
  echo "$label total_seconds=$SECONDS status=$?" >> "$OUT/timings.txt"
  kill $poller 2>/dev/null
  cp "/work/ocr_$label.vllm.log" "$OUT/$label.vllm.log"
  du -sh "$2"/* "$2"/home/.* "$2"/home/.cache/* /tmp/torchinductor_* /root/.triton /root/.cache/* 2>/dev/null | sed "s/^/$label du /" >> "$OUT/timings.txt"
}

restore() {  # restore <compile cache root>
  SECONDS=0
  hf download "$DATASET" --repo-type dataset --include "$CACHES" --local-dir /work/caches --format quiet
  mkdir -p "$1" && tar xf "/work/caches/$CACHES" -C "$1"
  echo "restore_seconds=$SECONDS" >> "$OUT/timings.txt"
}

case $MODE in
  volume)
    start cold /models
    start warm /models
    tar cf /work/compile_caches.tar -C /models vllm home
    ls -la /work/compile_caches.tar >> "$OUT/timings.txt"
    hf upload "$DATASET" /work/compile_caches.tar "$CACHES" --repo-type dataset --format quiet ;;
  restore)
    restore /c
    start restored /c ;;
  baked)
    SECONDS=0
    hf download lightonai/LightOnOCR-3-4B --revision b71010f095dc3735de7ee6b9969bff8f8f50b39a --format quiet > /dev/null
    echo "weights_download_seconds=$SECONDS" >> "$OUT/timings.txt"
    start weights_only /c_empty
    restore /c
    HF_HUB_OFFLINE=1 start baked /c ;;
  triton)
    export TRITON_CACHE_DIR=/work/triton_cache
    start cold /models
    key=triton_cache/$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1 | tr ' ' _).tar
    tar cf /work/triton.tar -C "$TRITON_CACHE_DIR" . && ls -la /work/triton.tar >> "$OUT/timings.txt"
    hf upload "$DATASET" /work/triton.tar "$key" --repo-type dataset --format quiet
    echo "uploaded $key" >> "$OUT/timings.txt"
    start warm /models ;;
  bucket)
    start bucket_first /bucket/a100
    start bucket_second /bucket/a100 ;;
esac
cat "$OUT/timings.txt"
hf upload "$DATASET" "$OUT" "jobs/$NAME/out" --repo-type dataset --format quiet
