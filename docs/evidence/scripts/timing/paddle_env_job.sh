#!/bin/bash
# Runs inside a CPU HF job on vllm/vllm-openai:v0.34.0: builds the PP-OCRv6 venv at /work/paddle,
# downloads the PP-OCRv6 model files, and uploads both as one tar.zst to the private dataset.
# Usage: paddle_env_job.sh <dataset> <path in dataset>
set -euo pipefail
DATASET=$1 TARGET=$2
WHEEL=paddlepaddle_gpu-3.2.2-cp312-cp312-linux_x86_64.whl
fetch_part() {  # fetch_part <url> <file> <first byte> <last byte>: retried; a stalled request is dropped
  for _ in $(seq 8); do
    curl -sf --connect-timeout 20 --speed-limit 500000 --speed-time 20 -r "$3-$4" -o "$2" "$1" \
      && [ "$(stat -c %s "$2")" = "$(($4 - $3 + 1))" ] && return 0
    sleep 2
  done
  return 1
}
fetch() {  # fetch <url> <file>: the file in 32 parallel range requests
  local size part last pids=()
  size=$(curl -sIL "$1" | tr -d '\r' | awk 'tolower($1) == "content-length:" {n = $2} END {print n}')
  part=$((size / 32 + 1))
  for i in $(seq 0 31); do
    last=$(((i + 1) * part - 1)); [ "$last" -ge "$size" ] && last=$((size - 1))
    fetch_part "$1" "$2.$i" $((i * part)) "$last" & pids+=($!)
  done
  for pid in "${pids[@]}"; do wait "$pid" || return 1; done
  for i in $(seq 0 31); do cat "$2.$i"; done > "$2" && rm "$2".*
  [ "$(stat -c %s "$2")" = "$size" ]
}

apt-get update -qq >/dev/null && apt-get install -y -qq zstd >/dev/null
mkdir -p /work/wheels
fetch "https://paddle-whl.cdn.bcebos.com/stable/cu126/paddlepaddle-gpu/$WHEEL" "/work/wheels/$WHEEL"
echo "wheel_seconds=$SECONDS"
uv venv -q --python /usr/bin/python3 /work/paddle
UV_EXCLUDE_NEWER=2026-12-04T21:00:00Z uv pip install -q --python /work/paddle/bin/python \
  "/work/wheels/$WHEEL" paddleocr==3.7.0 pymupdf==1.27.2.3 httpx pillow numpy
echo "install_seconds=$SECONDS"
# paddle-gpu cannot be imported without a GPU driver, so the model files come straight from the Hub,
# in the layout PaddleX itself writes.
for model in PP-OCRv6_medium_det PP-OCRv6_medium_rec; do
  hf download "PaddlePaddle/$model" --local-dir "/root/.paddlex/official_models/$model" --format quiet >/dev/null
done
uv pip freeze --python /work/paddle/bin/python > /work/paddle_env.freeze.txt
tar -C / -cf - work/paddle root/.paddlex | zstd -q -T0 -3 -o /work/paddle_env.tar.zst
ls -la /work/paddle_env.tar.zst
echo "packed_seconds=$SECONDS"
hf upload "$DATASET" /work/paddle_env.tar.zst "$TARGET" --repo-type dataset --format quiet
hf upload "$DATASET" /work/paddle_env.freeze.txt "${TARGET%.tar.zst}.freeze.txt" --repo-type dataset --format quiet
echo "uploaded_seconds=$SECONDS"
