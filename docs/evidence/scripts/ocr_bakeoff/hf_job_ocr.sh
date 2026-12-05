#!/bin/bash
# Runs inside an HF Job: hf_job_ocr.sh <runner.py> <model id> <name> [runner args...]
# Reads PDFs (folder $PDFS, default pdfs) and code from the private bench repo, writes outputs/<name>* back to it, even on failure.
set -uo pipefail
REPO=${HF_USER:?}/invoice-ocr-bench
PDFS=${PDFS:-pdfs}
pip install -q pymupdf httpx huggingface_hub
hf download "$REPO" --repo-type dataset --local-dir /work --include "$PDFS/*" --include "code/*"
mkdir -p /work/out
cd /work/code
python3 "$1" "$2" "/work/out/$3" --pdf-dir "/work/$PDFS" "${@:4}" 2>&1 | tee "/work/out/$3.job.log"
status=${PIPESTATUS[0]}
hf upload "$REPO" /work/out outputs --repo-type dataset --commit-message "OCR outputs: $3"
exit "$status"
