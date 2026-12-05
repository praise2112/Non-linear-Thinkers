"""Run the pipeline of the current directory's repo on one set and log every Apertus call: model, kind, cache hit, failure.

Usage (from a repo worktree): [OFFLINE=1] uv run python ../count_reader_calls.py <log jsonl> <pipeline args...>
"""
import json
import os
import sys
import threading
import traceback
from pathlib import Path

from dotenv import dotenv_values

from invoice_pipeline import __main__ as pipeline
from invoice_pipeline import decision, extraction, totals
from invoice_pipeline.llm import ApertusAnswerError, ApertusClient

KINDS = {
    extraction.SYSTEM: "extract", totals.TOTALS_SYSTEM: "totals", decision.SYSTEM: "decide",
    extraction.IBAN_SYSTEM: "iban", extraction.UID_SYSTEM: "uid", extraction.NUMBER_SYSTEM: "number",
    extraction.TERMS_SYSTEM: "terms", extraction.COUNTRY_SYSTEM: "country", extraction.ADDRESS_SYSTEM: "address",
    extraction.CURRENCY_SYSTEM: "currency",
}
log_path = Path(sys.argv[1])
lock = threading.Lock()
original = ApertusClient.json_answer


def logged(self, system, user, schema, max_tokens, *args, **kwargs):
    frames = traceback.extract_stack()
    names = [frame.name for frame in frames]
    invoice_id = next((frame.f_locals["invoice_id"] for frame in _frames() if "invoice_id" in frame.f_locals), None)
    before = self.gateway_calls
    entry = {"id": invoice_id, "model": self.model, "kind": KINDS.get(system, system[:40]),
             "in_fallback": "with_fallback" in names}
    try:
        return original(self, system, user, schema, max_tokens, *args, **kwargs)
    except ApertusAnswerError:
        entry["failed"] = True
        raise
    finally:
        entry["gateway"] = self.gateway_calls - before
        with lock, log_path.open("a") as log:
            log.write(json.dumps(entry) + "\n")


def _frames():
    frame = sys._getframe(2)
    while frame:
        yield frame
        frame = frame.f_back


ApertusClient.json_answer = logged
if os.environ.get("OFFLINE") == "1":
    # Cache only: any uncached request fails on a dead port and shows up as a pipeline error.
    pipeline.dotenv_values = lambda: {**dotenv_values(), "LLM_BASE_URL": "http://127.0.0.1:9"}
sys.argv = ["invoice_pipeline", *sys.argv[2:]]
pipeline.main()
