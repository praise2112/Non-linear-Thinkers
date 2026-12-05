# Prebuilt PP-OCRv6 environment

A ready Paddle venv for the `vllm/vllm-openai:v0.34.0` image, so a job does not install
`paddlepaddle-gpu` (a 1.9 GB wheel from Baidu's server, which can take seconds or many minutes).

- File: `paddle_env/vllm-v0.34.0_paddle-gpu-3.2.2-cu126_paddleocr-3.7.0.tar.zst` in the private
  dataset `<hf-user>/invoice-ocr-bench`. Package list: the `.freeze.txt` next to it.
- Holds `/work/paddle` (paddlepaddle-gpu 3.2.2 cu126, paddleocr 3.7.0, pymupdf 1.27.2.3) and the
  PP-OCRv6 medium det and rec model files in `/root/.paddlex/official_models`.
- Works only on that image and at those paths: the venv points at the image's `/usr/bin/python3`.
- 3.4 GB. On an h200 job the restore below took 20 s, and PP-OCRv6 then loaded on the GPU in 3.3 s
  with no model download.

## Restore (inside a job on vllm/vllm-openai:v0.34.0, `--secrets HF_TOKEN`)

```bash
apt-get update -qq && apt-get install -y -qq zstd
hf download <hf-user>/invoice-ocr-bench \
  paddle_env/vllm-v0.34.0_paddle-gpu-3.2.2-cu126_paddleocr-3.7.0.tar.zst \
  --repo-type dataset --local-dir /work/cache --format quiet
zstd -dc /work/cache/paddle_env/vllm-v0.34.0_paddle-gpu-3.2.2-cu126_paddleocr-3.7.0.tar.zst | tar -C / -xf -
```

Then run PP-OCRv6 as before, with the venv's Python and the pipeline code on `PYTHONPATH`:

```bash
PYTHONPATH=src /work/paddle/bin/python -m invoice_pipeline.second_ocr --device gpu --workers 4 \
  --pdf-dir <pdfs> --out-dir <second ocr dir>
```

Start it after the vLLM server reports healthy, so Paddle takes no GPU memory while vLLM sizes its cache.

## Rebuild

`bash explore/timing/launch_paddle_env.sh` runs `paddle_env_job.sh` in one cpu-upgrade job
($0.03/h) and overwrites the file.
