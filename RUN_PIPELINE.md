# Run the invoice pipeline

Run these commands from the repository root. You need `make`, `uv`, the invoice PDFs, Elsinore’s SQLite database, and access to an Apertus gateway.

## Set up

```sh
make install
make download-data
cp -n .env.example .env
```

`make download-data` requires Kaggle credentials and access to the competition. If you already have the files, put the PDFs under `data/test/` or `data/train/` and the database at `data/elsinore.sqlite`.

In `.env`, set `LLM_BASE_URL` to your Apertus gateway URL and fill in `LLM_API_KEY`. Set `LLM_NAME` to a model available on your gateway, such as `apertus-v1-5-8b` or `apertus-v1-5-70b-thinking`. Keep `.env` local.

## Run from PDFs

The local OCR path requires an NVIDIA GPU and `vllm` on `PATH`. Install the project's documented version on the GPU host, then run the pipeline.

```sh
uv tool install vllm==0.34.0
mkdir -p .cache/pipeline/test
make predict SUBMISSION=.cache/pipeline/test/submission.csv
```

If LightOnOCR is already served on another machine, use its OpenAI-compatible endpoint. The [README](README.md#run-it) has the server launch command.

```sh
mkdir -p .cache/pipeline/test
make predict OCR_BASE_URL=http://gpu-host:8000/v1 \
  SUBMISSION=.cache/pipeline/test/submission.csv
```

`make predict` runs LightOnOCR, the PDF text/PP-OCR spelling reader, and Swiss QR decoding before calling Apertus for extraction and running validation. The CSV and its companion `submission.reasons.jsonl` are written under `.cache/pipeline/test/`, which Git ignores. Use fresh `OCR_DIR` and `SECOND_OCR_DIR` values when switching PDF inputs, since the readers reuse files by invoice ID.

## Use Hugging Face Jobs for OCR

With the `hf` CLI installed, sign in with `hf auth login`. Set `HF_DATASET` to a private dataset you control before running the job. This uploads the selected PDFs and pipeline source to that dataset. Run Apertus locally afterward using the downloaded evidence.

```sh
make ocr-hf HF_DATASET=your-account/your-private-dataset
```

## Run predictions from existing OCR and QR evidence

Use this after `make ocr-hf` or to repeat predictions with a different Apertus model. The second text directory must contain `<id>.txt`, `<id>.spelling.json`, and `<id>.qr.json` for each invoice.

```sh
mkdir -p .cache/pipeline/test
uv run python -m invoice_pipeline --pdf-evidence \
  --text-dir .cache/ocr/test \
  --second-text-dir .cache/ocr/test_paddle \
  --out .cache/pipeline/test/submission.csv
```

Add `--model apertus-v1-5-70b-thinking` to override `LLM_NAME`. For a thinking model, `--reasoning-effort low` requests low reasoning effort. Use a different `--out` path to keep both runs locally.

## Run and score the training split

```sh
mkdir -p .cache/pipeline/train
make predict PDF_DIR=data/train OCR_DIR=.cache/ocr/train \
  SECOND_OCR_DIR=.cache/ocr/train_paddle \
  SUBMISSION=.cache/pipeline/train/submission.csv
make score PREDICTIONS=.cache/pipeline/train/submission.csv
```

Run `make test` to check the pipeline locally without a live OCR server or Apertus gateway.
