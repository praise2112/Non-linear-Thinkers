# Submission Readiness Report

## Environment status

- Project is on `codex/memory-layer`.
- Restored the project environment with `uv sync --locked`; 70 packages were installed from the
  existing lock. `uv lock --check` passed, `uv sync --locked --check` reported no changes, and
  `uv.lock` was not modified.
- `python -m invoice_pipeline --help` succeeds in the restored environment.
- With `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `pytest tests -q -p no:cacheprovider` completed with
  **137 passed, 1 failed**. The failure is
  `tests/scoring_test.py::test_the_command_fails_and_names_the_predictions_it_cannot_read`: it
  expects the raw Windows temp path in stderr, while the scorer emits the path inside Python's
  quoted/escaped `OSError` text. The failure is unrelated to Memory or submission generation.
- The optional `second-ocr` packages are not installed in this project `.venv`.
- There is no `.env`; `LLM_NAME`, `LLM_DECISION_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`, and
  `OCR_BASE_URL` are unset. The example config names `apertus-v1-5-8b`,
  `apertus-v1-5-70b`, and the gateway URL, but the API key is blank.
- `vllm` is not on PATH. The detected GPU is an NVIDIA GeForce RTX 3050 Laptop GPU with 4 GB;
  the repository documents 16 GB or more for its local LightOnOCR/vLLM setup.

## Dataset verification

Competition files are in `C:\Users\Elizabeth\Downloads\aperturs\hackapertus-artificialy`,
outside this checkout. The repository's default `data/` path is absent.

| Input | Verified count |
| --- | ---: |
| Training PDFs | 400, all unique stems |
| `train.csv` rows | 400, all unique IDs |
| Test PDFs | 200, all unique stems |

The database and `train.csv` are present beside the `train/` and `test/` folders. No OCR cache
exists at `.cache/ocr/test` or `.cache/ocr/test_paddle` in the pipeline checkout.

## Fixed validation manifest

Created [validation_manifest.csv](C:/Users/Elizabeth/Downloads/aperturs/Non-linear-Thinkers/output/memory_validation/validation_manifest.csv)
and its summary JSON. It contains 80 fixed IDs, stratified to 40 `pay` and 40 `not_pay`, and all
80 selected PDFs were verified present.

To reduce leakage from `paid_invoices`, the manifest excludes rows with an exact normalized UID
and invoice number already present together in history. It also excludes rows missing UID or
invoice number, because their overlap cannot be screened reliably. Of 400 labeled rows, 31 were
excluded for direct history overlap and 37 for missing those identity fields. The remaining
eligible pool had 168 `pay` and 164 `not_pay` invoices. Selection is deterministic using the
documented SHA-256 ranking seed in `scripts/prepare_validation_manifest.py`.

## Pipeline execution and Memory comparison

**The full prediction pipeline was not run in either mode.** The blocker is a combination of:

1. No Apertus configuration or API key, and no explicit authorization to make external model
   calls.
2. No OCR text caches.
3. No `vllm` executable; the detected 4 GB GPU is below the repository's documented 16 GB local
   OCR requirement. No remote `OCR_BASE_URL` is configured.
4. The real dataset and records database are outside the checkout's default `data/` path.
5. The installed Windows `make.exe` failed to start with a DLL relocation error when `make predict`
   and `make predict MEMORY=true` were attempted; neither command reached its recipes.

The paired evaluation script is prepared at
[evaluate_memory.py](C:/Users/Elizabeth/Downloads/aperturs/Non-linear-Thinkers/scripts/evaluate_memory.py).
Its preflight returned `not_executable` because model calls are disabled unless explicitly
authorized with `--allow-model-calls`. No Memory OFF/ON predictions, score comparison, field
differences, decision changes, or latency measurements were produced.

## Submission format

The official header is exactly `id,extraction,disposition`, from
`utils.constants.SubmissionColumn`. The scorer validates those columns and reports the extraction
score, balanced classification accuracy, and their product. No official schema or scoring code was
changed.

**No submission CSV was generated.** A 200-row file will only be created after the OCR, extraction,
decision, and output path all run successfully. Creating a placeholder or partial file would not be
a valid competition submission.

## Remaining blockers and next actions

1. Provide a configured Apertus gateway and API key, and explicitly authorize model execution for
   the paired validation. The evaluation script then uses the same fixed manifest, OCR files,
   model settings, and official scorer for both runs.
2. Provide LightOnOCR text for the 200 test PDFs and the 80 validation PDFs, either from a working
   vLLM host or a machine meeting the documented GPU requirement. Produce matching PP-OCR text for
   each set if it is part of the intended run.
3. Point the pipeline to the external PDFs and SQLite database or place them under the repository's
   expected `data/` paths without committing the competition data.
4. Resolve or separately accept the existing scorer CLI path-escaping test failure; rerun the full
   suite after that environment/test issue is addressed.
5. Run Memory OFF/ON validation first. Review the measured score, field changes, decisions, errors,
   and latency before generating the final 200-row test submission.
