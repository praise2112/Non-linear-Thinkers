#!/bin/bash
# Runs inside the Hugging Face Job that ocr_hf.sh starts: LightOnOCR, PP-OCRv6 and the QR codes on one GPU.
# The QR decoding runs on the CPU while LightOnOCR does; PP-OCRv6 follows on the GPU.
# Usage: ocr_hf_job.sh <private HF dataset> <job name>; the outputs go back to jobs/<name>/out/.
set -uo pipefail
DATASET=$1 NAME=$2
WORK=/work/jobs/$NAME
OUT=$WORK/out
mkdir -p "$OUT"
cd /work && pip install -q pymupdf==1.27.2.3 httpx pillow zxing-cpp==3.2.1
hf download "$DATASET" --repo-type dataset --include "jobs/$NAME/pdfs/*" --local-dir /work
pages=$(python3 -c "import pymupdf, pathlib; print(sum(len(pymupdf.open(p)) for p in pathlib.Path('$WORK/pdfs').glob('*.pdf')))")
echo "pdfs=$(ls "$WORK/pdfs" | wc -l) pages=$pages gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader)" | tee "$OUT/timings.txt"

# The dataset may hold a prebuilt Paddle venv for this image, which restores in seconds; else pip installs it.
PADDLE_ENV=paddle_env/vllm-v0.34.0_paddle-gpu-3.2.2-cu126_paddleocr-3.7.0.tar.zst
( (hf download "$DATASET" "$PADDLE_ENV" --repo-type dataset --local-dir /work/cache --format quiet \
   && apt-get update -qq && apt-get install -y -qq zstd \
   && zstd -dc "/work/cache/$PADDLE_ENV" | tar -C / -xf -) \
  || (pip install -q uv && uv venv -q --seed /work/paddle \
   && /work/paddle/bin/pip install -q paddlepaddle-gpu==3.2.2 -i https://www.paddlepaddle.org.cn/packages/stable/cu126/ \
   && /work/paddle/bin/pip install -q paddleocr==3.7.0 pymupdf==1.27.2.3 httpx pillow numpy) ) \
  > "$OUT/paddle_install.log" 2>&1 &
install_pid=$!

# vLLM's first start compiles Triton kernels for minutes; the dataset may hold that cache for this GPU model.
export TRITON_CACHE_DIR=/work/triton_cache
cache_tar=triton_cache/$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1 | tr ' ' _).tar
mkdir -p "$TRITON_CACHE_DIR"
hf download "$DATASET" --repo-type dataset --include "$cache_tar" --local-dir /work/cache --format quiet >/dev/null
if [ -f "/work/cache/$cache_tar" ]; then
  tar xf "/work/cache/$cache_tar" -C "$TRITON_CACHE_DIR" && echo "triton_cache=$cache_tar" | tee -a "$OUT/timings.txt"
else
  echo "triton_cache=none ($cache_tar not in the dataset)" | tee -a "$OUT/timings.txt"
fi

SECONDS=0
PYTHONPATH=src python3 -m invoice_pipeline.qr_bill --pdf-dir "$WORK/pdfs" --out-dir "$OUT/qr" > "$OUT/qr.log" 2>&1 &
qr_pid=$!
PYTHONPATH=src python3 -m invoice_pipeline.ocr --pdf-dir "$WORK/pdfs" --out-dir "$OUT/ocr" --workers 64 \
  --serve-args="--no-enable-prefix-caching --mm-processor-cache-gb 0 --max-num-batched-tokens 16384" 2>&1 | tee "$OUT/ocr.log"
ocr_status=${PIPESTATUS[0]}
echo "ocr_seconds=$SECONDS" | tee -a "$OUT/timings.txt"

wait "$install_pid"
echo "second_ocr_install_wait_seconds=$SECONDS" | tee -a "$OUT/timings.txt"
# PP-OCRv6 shares the GPU's compute badly with vLLM, so it runs after LightOnOCR with one worker per 7 GB free.
free_mib=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1)
workers=$(( free_mib < 7000 ? 1 : free_mib < 56000 ? free_mib / 7000 : 8 ))
started=$SECONDS
PYTHONPATH=src /work/paddle/bin/python -m invoice_pipeline.second_ocr --device gpu --workers "$workers" \
  --pdf-dir "$WORK/pdfs" --out-dir "$OUT/second_ocr" 2>&1 | tee "$OUT/second_ocr.log"
second_status=${PIPESTATUS[0]}
echo "second_ocr_seconds=$((SECONDS - started)) second_ocr_workers=$workers free_mib=$free_mib" | tee -a "$OUT/timings.txt"
wait "$qr_pid"
qr_status=$?
echo "all_seconds=$SECONDS" | tee -a "$OUT/timings.txt"

hf upload "$DATASET" "$OUT" "jobs/$NAME/out" --repo-type dataset
exit $(( ocr_status || second_status || qr_status ))
