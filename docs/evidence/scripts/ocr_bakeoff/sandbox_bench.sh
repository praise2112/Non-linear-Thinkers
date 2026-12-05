#!/bin/bash
# Runs in the HF sandbox: OCR the 80 bench PDFs with each vLLM model in turn, uploading each result.
set -uo pipefail
REPO=${HF_USER:?}/invoice-ocr-bench
cd /work
pip install -q pymupdf httpx huggingface_hub
hf download "$REPO" --repo-type dataset --local-dir /work --include "pdfs/*"
mkdir -p out

run() {  # <name> <model id> [run_lighton args...]
    local name=$1 model=$2; shift 2
    echo "=== $name start $(date +%T)"
    python3 code/run_lighton.py "$model" "out/$name" --pdf-dir pdfs --workers 16 "$@" > "out/$name.job.log" 2>&1
    echo "=== $name exit $? $(date +%T): $(tail -1 "out/$name.job.log")"
    hf upload "$REPO" out outputs --repo-type dataset --commit-message "OCR outputs: $name" > /dev/null
}

run paddleocr_vl PaddlePaddle/PaddleOCR-VL-1.8 --prompt-file code/prompts/paddleocr_vl.txt \
    --max-tokens 4096 --max-model-len 16384 --no-enable-prefix-caching --mm-processor-cache-gb 0
run ovisocr3 ATH-MaaS/OvisOCR3 --prompt-file code/prompts/ovisocr3.txt --max-tokens 4096 --max-model-len 16384
run nemotron_parse nvidia/Nemotron-3.5-Parse --prompt-file code/prompts/nemotron_parse.txt --text-first \
    --max-tokens 6000 --max-model-len 16384
echo "=== all done $(date +%T)"
