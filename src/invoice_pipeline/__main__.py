"""Read OCR text per invoice, extract with Apertus, apply the payment controls.

Writes a submission CSV and a reasons file (one JSON line per invoice).
"""

import argparse
import csv
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import dotenv_values
from openai import OpenAIError

from utils.constants import Disposition, SubmissionColumn
from utils.models import InvoiceExtraction

from .checks import Records
from .llm import ApertusAnswerError, ApertusClient
from .pipeline import process_invoice

PIPELINE_ERROR = "pipeline error, not checked: "


def main():
    parser = argparse.ArgumentParser(description="Extract invoice fields and decide pay or not_pay.")
    parser.add_argument("--text-dir", type=Path, required=True, help="one <id>.txt per invoice")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--second-text-dir", type=Path, required=True, help="one <id>.txt per invoice from PP-OCR")
    parser.add_argument("--pdf-evidence", action="store_true", help="require PDF spelling and Swiss QR sidecars")
    parser.add_argument("--ids", type=Path, help="CSV with an id column; default: every text file")
    parser.add_argument("--records", type=Path, default=Path("data/elsinore.sqlite"))
    parser.add_argument("--cache-dir", type=Path, default=Path(".cache/apertus"))
    parser.add_argument("--model", help="Apertus gateway model (defaults to LLM_NAME)")
    parser.add_argument("--max-completion-tokens", type=int, help="override the completion cap for every gateway call")
    parser.add_argument("--reasoning-effort", choices=["low"], help="request low reasoning effort on a thinking model")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if args.max_completion_tokens is not None and args.max_completion_tokens < 1:
        parser.error("--max-completion-tokens must be positive")
    os.environ.update({name: value for name, value in dotenv_values().items() if value})

    if args.ids:
        with args.ids.open() as ids_file:
            ids = [row[SubmissionColumn.ID] for row in csv.DictReader(ids_file)]
    else:
        ids = sorted(path.stem for path in args.text_dir.glob("*.txt"))
    model = args.model or os.environ["LLM_NAME"]
    if args.reasoning_effort and not model.endswith("-thinking"):
        parser.error("--reasoning-effort requires a thinking model")
    reader = ApertusClient(model, args.cache_dir)
    reader.reasoning_effort = args.reasoning_effort
    reader.max_completion_tokens = args.max_completion_tokens
    records = Records(args.records)

    def run_or_hold(invoice_id: str) -> dict:
        """An invoice the pipeline cannot read is not paid; the error goes into its reason."""
        try:
            text = (args.text_dir / f"{invoice_id}.txt").read_text()
            spelling = (args.second_text_dir / f"{invoice_id}.txt").read_text()
            evidence = {}
            qr_path = args.second_text_dir / f"{invoice_id}.qr.json"
            spelling_path = args.second_text_dir / f"{invoice_id}.spelling.json"
            if args.pdf_evidence or qr_path.exists() or spelling_path.exists():
                evidence["qr"] = json.loads(qr_path.read_text())
                evidence["spelling_pages"] = json.loads(spelling_path.read_text())
            return {"id": invoice_id, **process_invoice(reader, text, spelling, records, **evidence)}
        except (ApertusAnswerError, OpenAIError, ValueError, OSError) as error:
            print(f"{invoice_id}: {error!r}", flush=True)
            return {"id": invoice_id, "extraction": InvoiceExtraction(), "decision": Disposition.NOT_PAY.value,
                    "apertus_reason": f"{PIPELINE_ERROR}{error!r}", "needs_review": True, "review_reasons": [{"field": None, "reason": "pipeline_error"}], "provenance": {},
                    "reason_codes": ["pipeline_error"], "rules_fired": [], "vat_lines": [], "reread_fields": []}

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
    print(f"{reader.model}: {reader.gateway_calls} gateway calls, {reader.tokens} tokens")
    failed = [result["id"] for result in results if result["apertus_reason"].startswith(PIPELINE_ERROR)]
    if failed:
        sys.exit(f"{len(failed)} invoices hit a pipeline error and were written as not_pay: {', '.join(failed)}")


if __name__ == "__main__":
    main()
