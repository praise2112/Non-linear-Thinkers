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

from dotenv import dotenv_values
from openai import OpenAIError

from utils.constants import Disposition, SubmissionColumn
from utils.models import InvoiceExtraction

from .checks import Records, check, check_printed_ibans, check_qr, check_sums
from .decision import decide
from .extraction import extract, with_reasked_iban
from .llm import ApertusAnswerError, ApertusClient, CacheMissError
from .spelling import with_printed_spelling
from .totals import (
    read_totals,
    reread_totals,
    to_totals,
    with_net_total_subtotal,
    with_reported_amounts,
    with_summed_bases_subtotal,
    with_totals_subtotal,
    without_unprinted_total,
)

PIPELINE_ERROR = "pipeline error, not checked: "


def main():
    parser = argparse.ArgumentParser(description="Extract invoice fields and decide pay or not_pay.")
    parser.add_argument("--text-dir", type=Path, required=True, help="one <id>.txt per invoice")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--second-text-dir", type=Path, help="one <id>.txt per invoice from PP-OCR")
    parser.add_argument("--qr-dir", type=Path, help="one <id>.json per invoice from `make qr`")
    parser.add_argument("--ids", type=Path, help="CSV with an id column; default: every text file")
    parser.add_argument("--records", type=Path, default=Path("data/elsinore.sqlite"))
    parser.add_argument("--cache-dir", type=Path, default=Path(".cache/apertus"))
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--offline", action="store_true", help="answer from --cache-dir only, never call the gateway")
    args = parser.parse_args()
    os.environ.update({name: value for name, value in dotenv_values().items() if value})

    if args.ids:
        with args.ids.open() as ids_file:
            ids = [row[SubmissionColumn.ID] for row in csv.DictReader(ids_file)]
    else:
        ids = sorted(path.stem for path in args.text_dir.glob("*.txt"))
    reader = ApertusClient(os.environ["LLM_NAME"], args.cache_dir, offline=args.offline)
    records = Records(args.records)

    def run_or_hold(invoice_id: str) -> dict:
        """An invoice the pipeline cannot read is not paid; the error goes into its reason."""
        try:
            return run(invoice_id)
        except (ApertusAnswerError, CacheMissError, OpenAIError, ValueError, OSError) as error:
            print(f"{invoice_id}: {error!r}", flush=True)
            return {"id": invoice_id, "extraction": InvoiceExtraction(), "decision": Disposition.NOT_PAY.value,
                    "apertus_reason": f"{PIPELINE_ERROR}{error!r}", "rules_fired": []}

    def run(invoice_id: str) -> dict:
        text = (args.text_dir / f"{invoice_id}.txt").read_text()
        with ThreadPoolExecutor(1) as side:
            fields = side.submit(extract, reader, text)
            totals_answer = read_totals(reader, text)
            extraction = fields.result()
        totals = to_totals(totals_answer, text)
        extraction = without_unprinted_total(extraction, totals, text)
        extraction = with_net_total_subtotal(with_totals_subtotal(extraction, totals, text), text)
        extraction = with_summed_bases_subtotal(extraction, totals, text)
        extraction = with_reasked_iban(reader, extraction, text)
        texts = (text,)
        if args.second_text_dir:
            second_text = (args.second_text_dir / f"{invoice_id}.txt").read_text()
            extraction = with_printed_spelling(extraction, second_text, text)
            texts += (second_text,)
        sums = check_sums(totals, text)
        if sums:
            sums = check_sums(with_reported_amounts(reread_totals(reader, text, totals_answer), extraction), text)
        hits = check(extraction, records) + sums
        payloads = json.loads((args.qr_dir / f"{invoice_id}.json").read_text()) if args.qr_dir else []
        hits += check_qr(extraction, payloads, texts) + check_printed_ibans(extraction, records, payloads, texts)
        decision = decide(reader, extraction, hits)
        return {"id": invoice_id, "extraction": extraction, "decision": decision.decision,
                "apertus_reason": decision.reason, "rules_fired": [asdict(hit) for hit in hits]}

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
    print(f"{reader.model}: {reader.gateway_calls} gateway calls, {reader.tokens} tokens (cache hits are free)")
    failed = [result["id"] for result in results if result["apertus_reason"].startswith(PIPELINE_ERROR)]
    if failed:
        sys.exit(f"{len(failed)} invoices hit a pipeline error and were written as not_pay: {', '.join(failed)}")


if __name__ == "__main__":
    main()
