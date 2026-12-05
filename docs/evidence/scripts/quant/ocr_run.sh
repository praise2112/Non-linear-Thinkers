#!/bin/bash
# Usage: ocr_run.sh <pdf dir> <out dir> <model repo> <revision>
# OCRs every PDF with that checkpoint (64 invoices in flight, the tuned serving flags); records timings and GPU memory.
set -uo pipefail
PDFS=$1 OUT=$2 MODEL=$3 REV=$4
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(mktemp -d)
cp -r "$HERE/ocr_src/src" "$SRC/"
sed -i -e "s|^MODEL = .*|MODEL = \"$MODEL\"|" -e "s|^REVISION = .*|REVISION = \"$REV\"|" "$SRC/src/invoice_pipeline/ocr.py"
mkdir -p "$OUT"
pages=$(python3 -c "import pymupdf, pathlib; print(sum(len(pymupdf.open(p)) for p in pathlib.Path('$PDFS').glob('*.pdf')))")
echo "pdfs=$(ls "$PDFS" | wc -l) pages=$pages gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader | tr ' ' _) model=$MODEL@$REV" | tee "$OUT/timings.txt"
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits -l 1 > "$OUT/smi.csv" &
smi_pid=$!
SECONDS=0
(until curl -sf http://127.0.0.1:8017/health >/dev/null; do sleep 1; done; echo "ready_seconds=$SECONDS" >> "$OUT/timings.txt") &
ready_pid=$!
PYTHONPATH="$SRC/src" python3 -m invoice_pipeline.ocr --pdf-dir "$PDFS" --out-dir "$OUT/ocr" --workers 64 \
  --vllm-args="--no-enable-prefix-caching --mm-processor-cache-gb 0 --max-num-batched-tokens 16384" 2>&1 | tee "$OUT/ocr.log"
status=${PIPESTATUS[0]}
echo "ocr_seconds=$SECONDS" | tee -a "$OUT/timings.txt"
kill $smi_pid $ready_pid 2>/dev/null
grep -iE "kernel|quantiz" "$OUT/ocr.vllm.log" | grep -v Warning | head -20 > "$OUT/kernels.txt"
exit $status
