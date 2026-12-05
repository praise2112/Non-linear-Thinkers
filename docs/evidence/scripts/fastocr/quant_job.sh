#!/bin/bash
# Runs inside an HF Job: quant_job.sh <dataset> <job name> <mode> <private model repo> [samples]
# Builds the checkpoint with llm-compressor in its own venv, uploads it to the (already private) repo, logs to the dataset.
set -euo pipefail
DATASET=$1 NAME=$2 MODE=$3 REPO=$4 SAMPLES=${5:-128}
OUT=/work/jobs/$NAME/out
mkdir -p "$OUT"
exec > >(tee "$OUT/quant.log") 2>&1
unset UV_OVERRIDE UV_INDEX_STRATEGY
uv venv -q /q && uv pip install -q --python /q/bin/python llmcompressor==0.15.0 torch==2.14.1 torchvision pymupdf==1.27.2.3
/q/bin/python -c "import transformers, torch, torchvision, llmcompressor; print(transformers.__version__, torch.__version__, torchvision.__version__, llmcompressor.__version__, torch.cuda.is_available())"
ARGS=()
if [ "$MODE" = gptq-w4a16 ]; then
  hf download "$DATASET" --repo-type dataset --include "jobs/train-20261204-182138/pdfs/*" --include "calib/best400_texts.tar.gz" --local-dir /work/dl --format quiet
  mkdir -p /work/texts && tar xzf /work/dl/calib/best400_texts.tar.gz -C /work/texts
  ARGS=(/work/dl/jobs/train-20261204-182138/pdfs /work/texts "$SAMPLES")
  echo "pdfs=$(ls /work/dl/jobs/train-20261204-182138/pdfs | wc -l) texts=$(ls /work/texts | wc -l)"
fi
SECONDS=0
/q/bin/python /work/quantize.py "$MODE" /work/ckpt "${ARGS[@]}"
echo "quantize_seconds=$SECONDS"
ls -la /work/ckpt; du -sh /work/ckpt
is_private() { /q/bin/python -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().model_info('$REPO').private)"; }
is_private && echo "$REPO is private before upload"
hf upload "$REPO" /work/ckpt . --repo-type model --commit-message "$MODE from $(cat /work/ckpt/BASE.txt)" --format quiet
is_private && echo "$REPO is private after upload"
/q/bin/python -c "from huggingface_hub import HfApi; print('revision', HfApi().model_info('$REPO').sha)"
