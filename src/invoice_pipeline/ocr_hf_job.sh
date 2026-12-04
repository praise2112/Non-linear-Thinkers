#!/bin/bash
# Runs inside the Hugging Face Job that ocr_hf.sh starts: LightOnOCR, then PP-OCRv6 on the same GPU.
# Paddle installs in the background while LightOnOCR runs.
# Usage: ocr_hf_job.sh <private HF dataset> <job name>; the texts go back to jobs/<name>/out/.
set -uo pipefail
DATASET=$1 NAME=$2
WORK=/work/jobs/$NAME
OUT=$WORK/out
mkdir -p "$OUT"
cd /work && pip install -q pymupdf==1.27.2.3 httpx pillow
hf download "$DATASET" --repo-type dataset --include "jobs/$NAME/pdfs/*" --local-dir /work
pages=$(python3 -c "import pymupdf, pathlib; print(sum(len(pymupdf.open(p)) for p in pathlib.Path('$WORK/pdfs').glob('*.pdf')))")
echo "pdfs=$(ls "$WORK/pdfs" | wc -l) pages=$pages gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader)" | tee "$OUT/timings.txt"

(pip install -q uv && uv venv -q --seed /work/paddle \
  && /work/paddle/bin/pip install -q paddlepaddle-gpu==3.2.2 -i https://www.paddlepaddle.org.cn/packages/stable/cu126/ \
  && /work/paddle/bin/pip install -q paddleocr==3.7.0 pymupdf==1.27.2.3 httpx pillow numpy) > "$OUT/paddle_install.log" 2>&1 &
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
PYTHONPATH=src python3 -m invoice_pipeline.ocr --pdf-dir "$WORK/pdfs" --out-dir "$OUT/ocr" --workers 64 \
  --serve-args="--no-enable-prefix-caching --mm-processor-cache-gb 0 --max-num-batched-tokens 16384" 2>&1 | tee "$OUT/ocr.log"
ocr_status=${PIPESTATUS[0]}
echo "ocr_seconds=$SECONDS" | tee -a "$OUT/timings.txt"

SECONDS=0
wait "$install_pid"
echo "second_ocr_install_wait_seconds=$SECONDS" | tee -a "$OUT/timings.txt"
SECONDS=0
PYTHONPATH=src /work/paddle/bin/python -m invoice_pipeline.second_ocr --device gpu --workers 4 \
  --pdf-dir "$WORK/pdfs" --out-dir "$OUT/second_ocr" 2>&1 | tee "$OUT/second_ocr.log"
second_status=${PIPESTATUS[0]}
echo "second_ocr_seconds=$SECONDS" | tee -a "$OUT/timings.txt"

hf upload "$DATASET" "$OUT" "jobs/$NAME/out" --repo-type dataset
exit $(( ocr_status || second_status ))
