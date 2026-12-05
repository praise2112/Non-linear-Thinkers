#!/bin/bash
# Runs inside an HF Job: job.sh <dataset> <job name> lighton|paddle. Writes jobs/<name>/out back to the dataset.
set -uo pipefail
DATASET=$1 NAME=$2 PART=$3
OUT=/work/out
mkdir -p "$OUT" /work/train
pip install -q pymupdf==1.27.2.3 httpx pillow
hf download "$DATASET" --repo-type dataset --include "pdfs/*" --include "heldoutpdfs/*" --include "freshpdfs/*" --local-dir /work/src_pdfs
cp /work/src_pdfs/*/*.pdf /work/train/
echo "pdfs=$(ls /work/train | wc -l) gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader)" | tee "$OUT/$PART.info"
cd /work/code
if [ "$PART" = lighton ]; then
  python3 speed.py lightonai/LightOnOCR-3-0.8B /work/train "$OUT/l08" 2>&1 | tail -5 | tee "$OUT/l08.log"
  python3 speed.py lightonai/LightOnOCR-3-4B /work/train "$OUT/l4" 2>&1 | tail -5 | tee "$OUT/l4.log"
else
  pip install -q uv && uv venv -q --seed /work/paddle \
    && /work/paddle/bin/pip install -q paddlepaddle-gpu==3.2.2 -i https://www.paddlepaddle.org.cn/packages/stable/cu126/ \
    && /work/paddle/bin/pip install -q paddleocr==3.7.0 pymupdf==1.27.2.3 numpy
  /work/paddle/bin/python paddle_boxes.py /work/train "$OUT/ppv6" 2>&1 | tail -5 | tee "$OUT/ppv6.log"
fi
hf upload "$DATASET" "$OUT" "jobs/$NAME/out" --repo-type dataset
