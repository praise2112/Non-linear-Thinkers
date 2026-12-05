#!/bin/bash
# Runs inside one a100 HF Job: quant_job.sh <dataset> <job name> <calib texts: dataset path, or - to transcribe> <stage>...
# A stage is <scheme>[+ocr]: quantize, upload to the scheme's private repo, and with +ocr OCR the 400 train PDFs with it.
# Every stage uploads its outputs to the dataset as it ends, so a later failure keeps earlier results.
set -uo pipefail
DATASET=$1 NAME=$2 CALIB_TEXTS=$3
shift 3
HERE=/work
OUT=/work/jobs/$NAME/out
PDFS=/work/dl/jobs/train-20261204-182138/pdfs
mkdir -p "$OUT"
exec > >(tee -a "$OUT/job.log") 2>&1
save() { hf upload "$DATASET" "$OUT" "jobs/$NAME/out" --repo-type dataset --format quiet --exclude "*.png" >/dev/null || echo "upload of outputs failed"; }
private() { python3 -c "from huggingface_hub import HfApi; import sys; sys.exit(not HfApi().model_info('$1').private)"; }
stamp() { echo "[$(date +%H:%M:%S) +${SECONDS}s] $*"; }

SECONDS=0
pip install -q pymupdf==1.27.2.3 httpx pillow
(unset UV_OVERRIDE UV_INDEX_STRATEGY; uv venv -q /q && uv pip install -q --python /q/bin/python llmcompressor==0.15.0 torch==2.14.1 torchvision pymupdf==1.27.2.3 \
  && /q/bin/python -c "import transformers, torch, llmcompressor; print('quant env', transformers.__version__, torch.__version__, llmcompressor.__version__)") > "$OUT/venv.log" 2>&1 &
venv_pid=$!
hf download "$DATASET" --repo-type dataset --include "jobs/train-20261204-182138/pdfs/*" --local-dir /work/dl --format quiet
stamp "pdfs=$(ls $PDFS | wc -l)"
REUSE=()
if [ "$CALIB_TEXTS" != - ]; then
  hf download "$DATASET" "$CALIB_TEXTS" --repo-type dataset --local-dir /work/dl --format quiet
  REUSE=(--texts "/work/dl/$CALIB_TEXTS")
fi
PYTHONPATH=$HERE/ocr_src/src python3 $HERE/calib_pages.py "$PDFS" /work/calib "${REUSE[@]}" || { stamp "calibration failed"; save; exit 1; }
cp /work/calib/calib.jsonl "$OUT/"; cp /work/calib/vllm.log "$OUT/" 2>/dev/null
stamp "calibration pages done"
wait $venv_pid || { cat "$OUT/venv.log"; save; exit 1; }
cat "$OUT/venv.log"
save

build() {  # build <scheme> <repo> <samples>: quantize, upload, append the revision to revisions.txt
  local scheme=$1 repo=$2 samples=${3:-400}
  stamp "build $scheme"
  private "$repo" || { echo "$repo is not private, not building"; return 1; }
  /q/bin/python $HERE/quantize.py "$scheme" /work/calib "/work/ckpt_$scheme" --samples "$samples" > "$OUT/build_$scheme.log" 2>&1 \
    || { tail -30 "$OUT/build_$scheme.log"; return 1; }
  du -sh "/work/ckpt_$scheme" | tee -a "$OUT/build_$scheme.log"
  private "$repo" && echo "$repo is private before upload" \
    && hf upload "$repo" "/work/ckpt_$scheme" . --repo-type model --commit-message "$scheme from $(head -1 /work/ckpt_$scheme/BASE.txt)" --format quiet >/dev/null \
    && private "$repo" && echo "$repo is private after upload" || return 1
  python3 -c "from huggingface_hub import HfApi; print('$scheme', '$repo', HfApi().model_info('$repo').sha)" | tee -a "$OUT/revisions.txt"
  stamp "built $scheme"
}
ocr() {  # ocr <scheme> <repo>
  local revision
  revision=$(awk -v s="$1" '$1 == s {print $3}' "$OUT/revisions.txt" | tail -1)
  stamp "ocr $1 at $revision"
  bash $HERE/ocr_run.sh "$PDFS" "$OUT/ocr_$1" "$2" "$revision"
  stamp "ocr $1 done"
}

declare -A REPO=([int8]=W8A8-INT8 [fp8-static]=FP8-Static [w8a16-gptq]=W8A16-GPTQ [w4a16-gptq]=W4A16-GPTQ [w4a16-awq]=W4A16-AWQ)
declare -A SAMPLES=([w4a16-awq]=128)
for stage in "$@"; do
  scheme=${stage%+ocr} repo=${HF_USER:?}/LightOnOCR-3-4B-${REPO[${stage%+ocr}]}-invoices
  if build "$scheme" "$repo" "${SAMPLES[$scheme]:-400}" && [ "$stage" != "$scheme" ]; then ocr "$scheme" "$repo"; fi
  save
done
stamp "all done"
