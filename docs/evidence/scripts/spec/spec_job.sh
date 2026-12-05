#!/bin/bash
# Runs inside the HF job: single-invoice latency without and with speculation, then 400-PDF throughput with it.
# The 400 run stops 17.5 min after start so the upload fits the job timeout.
# Usage: spec_job.sh <dataset> <job name> <pdf dir> <speculative config JSON>
set -uo pipefail
DATASET=$1 NAME=$2 PDFS=$3 SPEC=$4
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=/work/jobs/$NAME/out
mkdir -p "$OUT"
JOB_START=$SECONDS
FLAGS="--no-enable-prefix-caching --mm-processor-cache-gb 0 --max-num-batched-tokens 16384"
export PYTHONPATH=$HERE/src
export TRITON_CACHE_DIR=/work/triton_cache
echo "gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader | tr ' ' _) spec=$SPEC" | tee "$OUT/timings.txt"

cache_tar=triton_cache/$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1 | tr ' ' _).tar
mkdir -p "$TRITON_CACHE_DIR"
hf download "$DATASET" --repo-type dataset --include "$cache_tar" --local-dir /work/cache --format quiet >/dev/null
[ -f "/work/cache/$cache_tar" ] && tar xf "/work/cache/$cache_tar" -C "$TRITON_CACHE_DIR"

subset() {  # subset <ids file> <dir>: links those PDFs into dir
  mkdir -p "$2"
  while read -r id; do ln -sf "$PDFS/$id.pdf" "$2/$id.pdf"; done < "$1"
}
subset "$HERE/warmup_ids.txt" /work/warmup
subset "$HERE/latency_ids.txt" /work/latency

SERVER_PID=
start_server() {  # start_server <tag> [extra args...]; returns once this server's /health answers
  local tag=$1; shift
  local command
  curl -sf http://127.0.0.1:8017/health >/dev/null && { echo "$tag: port busy" | tee -a "$OUT/timings.txt"; return 1; }
  mapfile -d '' command < <(python3 -c 'import sys, invoice_pipeline.ocr as o; sys.stdout.write("\0".join(["vllm", "serve", o.MODEL, "--host", "127.0.0.1", "--port", str(o.PORT), *o.SERVE_ARGS]) + "\0")')
  local started=$SECONDS
  "${command[@]}" $FLAGS "$@" > "$OUT/$tag.vllm.log" 2>&1 &
  SERVER_PID=$!
  until curl -sf http://127.0.0.1:8017/health >/dev/null; do
    kill -0 "$SERVER_PID" 2>/dev/null || { echo "$tag server died" | tee -a "$OUT/timings.txt"; return 1; }
    sleep 1
  done
  echo "${tag}_ready_seconds=$((SECONDS - started))" | tee -a "$OUT/timings.txt"
}
stop_server() {
  kill "$SERVER_PID"
  wait "$SERVER_PID"
  for _ in $(seq 60); do
    [ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)" -lt 2000 ] && return
    sleep 1
  done
}
ocr() {  # ocr <tag> <pdf dir> <workers> [timeout seconds]
  local started=$SECONDS
  timeout "${4:-900}" python3 -m invoice_pipeline.ocr --base-url http://127.0.0.1:8017/v1 --pdf-dir "$2" \
    --out-dir "$OUT/$1" --workers "$3" > "$OUT/$1.log" 2>&1
  echo "$1_status=$? $1_seconds=$((SECONDS - started))" | tee -a "$OUT/timings.txt"
}
upload() { hf upload "$DATASET" "$OUT" "jobs/$NAME/out" --repo-type dataset --format quiet; }

start_server base || exit 1
ocr base_warmup /work/warmup 1
ocr base_latency /work/latency 1
stop_server
upload

# One spec server for both: its suffix corpus holds the warm-up and latency answers during the 400 run.
start_server spec --speculative-config "$SPEC" || { upload; exit 1; }
ocr spec_warmup /work/warmup 1
ocr spec_latency /work/latency 1
upload
pages=$(python3 -c "import pymupdf, pathlib; print(sum(len(pymupdf.open(p)) for p in pathlib.Path('$PDFS').glob('*.pdf')))")
echo "pages=$pages" | tee -a "$OUT/timings.txt"
ocr spec400 "$PDFS" 64 $((17 * 60 + 30 - (SECONDS - JOB_START)))
stop_server
upload
