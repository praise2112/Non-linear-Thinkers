.PHONY: help uv install download-data lint format test score ocr second-ocr qr ocr-hf predict
export PATH := $(HOME)/.local/bin:$(PATH)
COMPETITION ?= hackapertus-artificialy
GROUND_TRUTHS ?= data/train.csv
PREDICTIONS ?= train_submission.csv
ONLY_SUBMITTED ?= false
PDF_DIR ?= data/test
OCR_DIR ?= .cache/ocr/test
OCR_BASE_URL ?=
SECOND_OCR_DIR ?= .cache/ocr/test_paddle
QR_DIR ?= .cache/qr/test
SUBMISSION ?= submission.csv
HF_DATASET ?=
HF_FLAVOR ?= a100-large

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
	uv run python -m invoice_pipeline.ocr --pdf-dir "$(PDF_DIR)" --out-dir "$(OCR_DIR)" $(if $(OCR_BASE_URL),--base-url "$(OCR_BASE_URL)")

second-ocr: # OCR the PDFs of PDF_DIR into SECOND_OCR_DIR with PP-OCRv6 on CPU, to keep printed typos
	uv run --isolated --python 3.13 --extra second-ocr python -m invoice_pipeline.second_ocr --pdf-dir "$(PDF_DIR)" --out-dir "$(SECOND_OCR_DIR)"

qr: # decode the payment QR code of each PDF of PDF_DIR into QR_DIR, a check on the printed fields
	uv run python -m invoice_pipeline.qr_bill --pdf-dir "$(PDF_DIR)" --out-dir "$(QR_DIR)"

ocr-hf: # both OCR steps in one Hugging Face Job on a GPU (HF_FLAVOR), through the private dataset HF_DATASET
	bash src/invoice_pipeline/ocr_hf.sh "$(HF_DATASET)" "$(PDF_DIR)" "$(OCR_DIR)" "$(SECOND_OCR_DIR)" "$(HF_FLAVOR)"

predict: ocr second-ocr qr # read the OCR text with Apertus and write SUBMISSION, plus its .reasons.jsonl
	uv run python -m invoice_pipeline --text-dir "$(OCR_DIR)" --second-text-dir "$(SECOND_OCR_DIR)" --qr-dir "$(QR_DIR)" --out "$(SUBMISSION)"
