# Memory Layer Validation Report

## Scope and safety

Validation was performed on branch `codex/memory-layer`. No dependencies were installed, no
competition submission was made, and no external model/API calls were made. The target checkout
does not contain `data/` or `.cache/`; competition data was available separately at
`C:\Users\Elizabeth\Downloads\aperturs\hackapertus-artificialy`.

## Environment verification

The project requires Python >=3.12; the inspected interpreter is Python 3.12.10. Installed
required packages include `httpx`, `pandas`, `Pillow`, `pydantic`, and PyMuPDF. The following
declared runtime dependencies are missing from the active environment:

| Dependency | Status |
| --- | --- |
| `dateparser` | Missing |
| `openai` | Missing |
| `python-dotenv` (`dotenv`) | Missing |

The dev dependency `pytest` is installed. `ruff` and the `uv` command are unavailable. The optional
second-OCR packages `paddleocr==3.7.0` and `paddlepaddle==3.2.2` are installed.

## Tests and checks

- The actual `pytest tests` run did not collect the suite: three modules failed collection because
  `openai` is missing (`test_checks.py`, `test_memory.py`) and `dateparser` is missing
  (`test_printed.py`). No import stubs were used.
- Python AST parsing passed for 13 source and test files.
- `git diff --check` passed.
- Static comparison against the original `HEAD` version confirmed the `SYSTEM` prompt constant is
  unchanged. With Memory disabled, `decide()` still passes that same prompt and the existing user
  prompt construction to the model client. This is a source-level check, not an end-to-end run.
- The existing official submission writer still emits `id,extraction,decision`. Runtime CSV
  compatibility could not be exercised because the pipeline did not run.

## Actual data smoke check

The Memory provider was called directly, without OCR or model services, on the first 20 actual
training labels and the actual read-only competition SQLite database. No invoice text, identifiers,
or account values were printed.

| Observation | Count |
| --- | ---: |
| Exact UID vendor matches | 13 |
| Supporting-only vendor matches | 4 |
| No vendor match | 3 |
| Exact-UID matches with paid history | 13 |
| Blacklist contexts requiring human review | 1 |
| Historical discrepancy records | 3 |

The database SHA-256 was unchanged before and after the smoke check. This verifies basic vendor,
history, blacklist, and discrepancy retrieval on actual data; it is not a benchmark or paired model
evaluation.

## Original pipeline and Memory-enabled execution

Both requested commands were attempted:

- `make predict`
- `make predict MEMORY=true`

Neither reached the Makefile recipes. The available Windows `make.exe` failed to start with a DLL
relocation error. In addition, the target checkout has no configured `.env`, model environment
variables, OCR caches, or `data/test` directory. No model/API calls occurred. Consequently, OCR,
extraction, final decision, CSV output, graceful CLI fallback, and ON/OFF behavior were not
end-to-end exercised in this environment.

The optional provider now treats a non-string OCR text input as unavailable text hints, and turns
unexpected SQLite value/type errors into `MemoryUnavailableError` so the CLI can continue without
Memory. A discrepancy message was corrected to match the full-history currency check. These are
code changes from the reliability review; their pytest cases could not run because test collection
is blocked by missing dependencies.

## Paired evaluation preparation

Added `scripts/evaluate_memory.py`. It requires the same selected ID CSV, primary and optional
secondary OCR directories, records database, and ground-truth CSV for both runs. It hashes the
selected OCR files, keeps model/process configuration identical and isolates model caches between
runs, writes baseline and Memory
outputs to separate directories, compares extracted field paths and decisions, runs the official
`utils.score` scorer with `--only-submitted`, and records total wall-time overhead plus per-invoice
Memory lookup timing. The script requires an explicit `--allow-model-calls` flag and does not submit
to the competition platform.

Its preflight was run without the authorization flag and returned `not_executable` because
`dateparser`, `dotenv`, and `openai` are missing. No paired results or scores were fabricated.

## Reliability coverage and limitations

The focused Memory tests now include UID collisions in a non-unique database, multiple supporting
candidates, missing UID/IBAN, sparse history, duplicate invoice number, empty blacklist, a locked
or missing database, malformed OCR text, and unexpected historical values. These tests are present
but were not executable in the current environment because the test suite cannot collect.

The official database's unique UID constraint prevents UID collisions in its normal schema; the
collision test covers malformed or alternate databases. The existing deterministic `Records` rules
still require the records database to initialize. If that database is entirely unavailable, the
pre-existing pipeline cannot reach the optional Memory fallback. Memory-only query failures after
`Records` has initialized continue without Memory.

The feature adds Memory context and timing metadata to the local reasons JSONL when enabled; it does
not change the submission CSV schema. Decision outcomes may vary when a real model sees the optional
context, and no measured accuracy or latency comparison is available yet.

## Recommended next actions

1. Restore the project environment from its lock file after approval to install dependencies, and
   rerun `pytest tests` without stubs.
2. Place the validation OCR outputs and records database in the target checkout, then run the
   Memory reliability tests and verify CLI fallback with a controlled database failure.
3. After explicit authorization for model calls, run the paired evaluation on a fixed validation
   ID list and review field-level changes, decision changes, scorer output, and latency before
   considering Memory for the competition run.
