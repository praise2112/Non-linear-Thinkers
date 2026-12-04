"""Read OCR text per invoice, extract with Apertus, run the controls, let Apertus decide.

Writes a submission CSV and a reasons file (one JSON line per invoice).
"""

import argparse
import csv
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from dotenv import dotenv_values
from openai import OpenAIError

from utils.constants import Disposition, SubmissionColumn
from utils.models import InvoiceExtraction

from .checks import Records, check, check_sums
from .decision import decide
from .extraction import extract, with_reasked_iban
from .llm import ApertusAnswerError, ApertusClient
from .memory import MemoryProvider, MemoryUnavailableError
from .spelling import with_printed_spelling
from .totals import (
    extract_totals,
    with_reported_amounts,
    with_totals_subtotal,
    without_unprinted_total,
)

PIPELINE_ERROR = "pipeline error, not checked: "


def main():
    parser = argparse.ArgumentParser(description="Extract invoice fields and decide pay or not_pay.")
    parser.add_argument("--text-dir", type=Path, required=True, help="one <id>.txt per invoice")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--second-text-dir", type=Path, help="one <id>.txt per invoice from PP-OCR")
    parser.add_argument("--ids", type=Path, help="CSV with an id column; default: every text file")
    parser.add_argument("--records", type=Path, default=Path("data/elsinore.sqlite"))
    parser.add_argument(
        "--memory",
        action="store_true",
        help="Add read-only vendor and paid-invoice context to the decision prompt.",
    )
    parser.add_argument("--cache-dir", type=Path, default=Path(".cache/apertus"))
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    os.environ.update({name: value for name, value in dotenv_values().items() if value})

    if args.ids:
        with args.ids.open() as ids_file:
            ids = [row[SubmissionColumn.ID] for row in csv.DictReader(ids_file)]
    else:
        ids = sorted(path.stem for path in args.text_dir.glob("*.txt"))
    reader = ApertusClient(os.environ["LLM_NAME"], args.cache_dir)
    if "LLM_DECISION_NAME" not in os.environ:
        print(f"LLM_DECISION_NAME is not set: the 70B steps run on {os.environ['LLM_NAME']}", file=sys.stderr)
    decider = ApertusClient(os.environ.get("LLM_DECISION_NAME", os.environ["LLM_NAME"]), args.cache_dir)
    records = Records(args.records)
    memory = None
    if args.memory:
        try:
            memory = MemoryProvider(args.records)
        except MemoryUnavailableError:
            print(
                "Memory database unavailable; continuing with the original pipeline.",
                file=sys.stderr,
            )

    def with_fallback(read, text):
        try:
            return read(reader, text)
        except ApertusAnswerError:
            return read(decider, text)

    def run_or_hold(invoice_id: str) -> dict:
        """An invoice the pipeline cannot read is not paid; the error goes into its reason."""
        try:
            return run(invoice_id)
        except (ApertusAnswerError, OpenAIError, ValueError, OSError) as error:
            print(f"{invoice_id}: {error!r}", flush=True)
            return {"id": invoice_id, "extraction": InvoiceExtraction(), "decision": Disposition.NOT_PAY.value,
                    "apertus_reason": f"{PIPELINE_ERROR}{error!r}", "rules_fired": []}

    def run(invoice_id: str) -> dict:
        text = (args.text_dir / f"{invoice_id}.txt").read_text()
        totals = with_fallback(extract_totals, text)
        extraction = without_unprinted_total(with_fallback(extract, text), totals, text)
        extraction = with_totals_subtotal(extraction, totals, text)
        extraction = with_reasked_iban(decider, extraction, text)
        if args.second_text_dir:
            second_text = (args.second_text_dir / f"{invoice_id}.txt").read_text()
            extraction = with_printed_spelling(extraction, second_text)
        sums = check_sums(totals, text)
        if sums:
            sums = check_sums(with_reported_amounts(extract_totals(decider, text), extraction), text)
        hits = check(extraction, records) + sums
        memory_context = None
        memory_status = None
        memory_seconds = None
        if memory is not None:
            memory_started = perf_counter()
            try:
                memory_context = memory.retrieve(extraction, text)
                memory_status = "available"
            except MemoryUnavailableError:
                memory_status = "unavailable"
            memory_seconds = perf_counter() - memory_started
        decision = decide(decider, extraction, hits, memory_context=memory_context)
        result = {
            "id": invoice_id,
            "extraction": extraction,
            "decision": decision.decision,
            "apertus_reason": decision.reason,
            "rules_fired": [asdict(hit) for hit in hits],
        }
        if memory_context is not None:
            result["memory_context"] = memory_context
        if memory is not None:
            result["memory_status"] = memory_status
            result["memory_seconds"] = memory_seconds
        return result

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(run_or_hold, ids))
    with args.out.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(list(SubmissionColumn))
        writer.writerows([r["id"], r["extraction"].model_dump_json(), r["decision"]] for r in results)
    reasons_path = args.out.with_suffix(".reasons.jsonl")
    with reasons_path.open("w") as reasons:
        for result in results:
            reasons.write(json.dumps({**result, "extraction": result["extraction"].model_dump(mode="json")},
                                     ensure_ascii=False) + "\n")
    print(f"wrote {len(results)} predictions to {args.out} and reasons to {reasons_path}")
    for client in (reader, decider):
        print(f"{client.model}: {client.gateway_calls} gateway calls, {client.tokens} tokens (cache hits are free)")
    failed = [result["id"] for result in results if result["apertus_reason"].startswith(PIPELINE_ERROR)]
    if failed:
        sys.exit(f"{len(failed)} invoices hit a pipeline error and were written as not_pay: {', '.join(failed)}")


if __name__ == "__main__":
    main()
