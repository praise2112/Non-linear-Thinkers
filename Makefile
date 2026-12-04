.PHONY: help uv install download-data lint format test score ocr second-ocr qr ocr-hf predict docker-build \
	predict-docker reproduce demo
export PATH := $(HOME)/.local/bin:$(PATH)
COMPETITION ?= hackapertus-artificialy
GROUND_TRUTHS ?= data/train.csv
PREDICTIONS ?= train_submission.csv
ONLY_SUBMITTED ?= false
PDF_DIR ?= data/test
OCR_DIR ?= .cache/ocr/test
OCR_BASE_URL ?=
OCR_SERVE_ARGS ?=
SECOND_OCR_DIR ?= .cache/ocr/test_paddle
QR_DIR ?= .cache/qr/test
SUBMISSION ?= submission.csv
HF_DATASET ?=
HF_FLAVOR ?= h200
IMAGE ?= invoice-pipeline
OUT ?= out
CACHE ?= .cache
MODEL_CACHE ?= $(HOME)/.cache/invoice-pipeline-models
RECORDS ?= data/elsinore.sqlite
ENV_FILE ?= .env
DEMO_PORT ?= 8000
SECOND_PYTHON ?= uv run --isolated --python 3.13 --extra second-ocr python

help: # list the commands
	@awk -F ':.*# ' '/^[a-z-]+:.*# /{printf "%-14s %s\n", $$1, $$2}' Makefile

uv: # install uv, unless it is there
	@command -v uv > /dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh

install: uv # install the dependencies into .venv
	uv sync

download-data: # download the data of the competition from Kaggle into data/
	uv run kaggle competitions download $(COMPETITION) -p data
	uv run python -m zipfile -e data/$(COMPETITION).zip data
	rm data/$(COMPETITION).zip

lint: # check the code with ruff
	uv run ruff check

format: # format the code with ruff
	uv run ruff format

test: # run the tests of utils/, and yours if you add them to tests/
	uv run pytest tests

score: # score your train PREDICTIONS, against train's GROUND_TRUTHS; ONLY_SUBMITTED=true leaves out the invoices you did not predict
	uv run python -m utils.score "$(PREDICTIONS)" "$(GROUND_TRUTHS)" $(if $(filter true,$(ONLY_SUBMITTED)),--only-submitted)

ocr: # OCR the PDFs of PDF_DIR into OCR_DIR, with a local vLLM, or the server at OCR_BASE_URL
	uv run python -m invoice_pipeline.ocr --pdf-dir "$(PDF_DIR)" --out-dir "$(OCR_DIR)" $(if $(OCR_BASE_URL),--base-url "$(OCR_BASE_URL)") --serve-args "$(OCR_SERVE_ARGS)"

second-ocr: # OCR the PDFs of PDF_DIR into SECOND_OCR_DIR with PP-OCRv6 on CPU, to keep printed typos
	uv run --isolated --python 3.13 --extra second-ocr python -m invoice_pipeline.second_ocr --pdf-dir "$(PDF_DIR)" --out-dir "$(SECOND_OCR_DIR)"

qr: # decode the payment QR code of each PDF of PDF_DIR into QR_DIR, a check on the printed fields
	uv run python -m invoice_pipeline.qr_bill --pdf-dir "$(PDF_DIR)" --out-dir "$(QR_DIR)"

ocr-hf: # both OCR steps and the QR codes in one Hugging Face Job on a GPU (HF_FLAVOR), through the private dataset HF_DATASET
	bash src/invoice_pipeline/ocr_hf.sh "$(HF_DATASET)" "$(PDF_DIR)" "$(OCR_DIR)" "$(SECOND_OCR_DIR)" "$(QR_DIR)" "$(HF_FLAVOR)"

predict: ocr second-ocr qr # read the OCR text with Apertus and write SUBMISSION, plus its .reasons.jsonl
	uv run python -m invoice_pipeline --text-dir "$(OCR_DIR)" --second-text-dir "$(SECOND_OCR_DIR)" --qr-dir "$(QR_DIR)" --out "$(SUBMISSION)"

docker-build: # build the image IMAGE: vLLM with LightOnOCR, PP-OCRv6 on the GPU, and the pipeline
	docker build -t "$(IMAGE)" .

# ENV_FILE is mounted too: python-dotenv strips quotes around a value, docker --env-file does not.
predict-docker: docker-build # all steps in the image, on the PDFs of PDF_DIR: writes OUT/submission.csv and its .reasons.jsonl
	mkdir -p "$(OUT)" "$(CACHE)" "$(MODEL_CACHE)"
	docker run --rm --gpus all --ipc=host --user "$$(id -u):$$(id -g)" \
	  --env-file "$(ENV_FILE)" -v "$(abspath $(ENV_FILE))":/app/.env:ro -e OCR_SERVE_ARGS="$(OCR_SERVE_ARGS)" \
	  -v "$(abspath $(PDF_DIR))":/pdfs:ro -v "$(abspath $(RECORDS))":/records/elsinore.sqlite:ro \
	  -v "$(abspath $(OUT))":/out -v "$(abspath $(CACHE))":/cache -v "$(abspath $(MODEL_CACHE))":/models \
	  "$(IMAGE)"

# LLM_NAME is part of every cache key: a .env with another LLM_NAME overrides it and every answer misses.
reproduce: # rebuild the uploaded sub-v23 submission offline from the OCR texts and Apertus answers in reproduce/
	rm -rf .cache/reproduce && mkdir -p .cache/reproduce
	tar xzf reproduce/apertus.tar.gz -C .cache/reproduce
	LLM_NAME=apertus-v1-5-8b LLM_BASE_URL=http://offline.invalid LLM_API_KEY=unused \
	  uv run python -m invoice_pipeline --offline --text-dir reproduce/ocr/test \
	  --second-text-dir reproduce/ocr/test_paddle --qr-dir reproduce/qr/test \
	  --cache-dir .cache/reproduce/apertus --out .cache/reproduce/submission.csv
	echo "58c0a511e5098a9decc1d05316ccdf9b0201154991f62a3ebe47c7aa05d6ee14  .cache/reproduce/submission.csv" | sha256sum -c

demo: # the demo page on DEMO_PORT: live on the OCR server at OCR_BASE_URL, else a replay of OCR_DIR and SECOND_OCR_DIR from the Apertus cache
	uv run python -m invoice_pipeline.demo --port "$(DEMO_PORT)" --cache-dir "$(CACHE)/apertus" \
	  $(if $(OCR_BASE_URL),--ocr-base-url "$(OCR_BASE_URL)" --second-python "$(SECOND_PYTHON)",--text-dir "$(OCR_DIR)" --second-text-dir "$(SECOND_OCR_DIR)" --offline)
