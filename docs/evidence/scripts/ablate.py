"""Run the v14 pipeline with parts of the Apertus call flow switched off, to measure what each call buys.

Usage (from repo/): uv run python ../explore/ablate.py <variant> --text-dir D --out CSV [--ids CSV]
       [--second-text-dir D] [--cache-dir D] [--workers 8]
Variants: A baseline, B 8B only, C code decision, D no 70B VAT re-read, E no re-asks, F no totals read,
G decision on the 8B with field and totals reads in parallel, H decision on the 8B, reads in sequence.
Writes CSV, .reasons.jsonl and .stats.json (requests and new gateway calls per model and role, timings).
"""
import argparse
import csv
import hashlib
import json
import os
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from dotenv import dotenv_values

from invoice_pipeline import decision as decision_module
from invoice_pipeline import extraction as ex
from invoice_pipeline import totals as tot
from invoice_pipeline.checks import Records, check, check_sums
from invoice_pipeline.decision import decide
from invoice_pipeline.llm import ApertusAnswerError, ApertusClient, neutralize_markers
from invoice_pipeline.printed import is_printed_amount
from invoice_pipeline.spelling import with_printed_spelling

ROLES = {
    ex.SYSTEM: "extract", tot.TOTALS_SYSTEM: "totals", ex.UID_SYSTEM: "reask_uid",
    ex.CURRENCY_SYSTEM: "reask_currency", ex.TERMS_SYSTEM: "reask_terms", ex.COUNTRY_SYSTEM: "reask_country",
    ex.IBAN_SYSTEM: "reask_iban", decision_module.SYSTEM: "decide",
}
requests, new_calls, call_seconds = Counter(), Counter(), []
lock = threading.Lock()
original_answer = ApertusClient.json_answer


def counted_answer(self, system, user, schema, max_tokens):
    request = {"model": self.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "temperature": 0, "max_tokens": max_tokens}
    key = hashlib.sha256(json.dumps([request, schema], sort_keys=True).encode()).hexdigest()
    cold = not (self.cache_dir / f"{key}.json").exists()
    role = (self.model, ROLES.get(system, "other"))
    start = time.perf_counter()
    try:
        return original_answer(self, system, user, schema, max_tokens)
    finally:
        with lock:
            requests[role] += 1
            if cold:
                new_calls[role] += 1
                call_seconds.append((role, time.perf_counter() - start))


ApertusClient.json_answer = counted_answer


def extract_without_reasks(client, invoice_text):
    user = f"<invoice>\n{neutralize_markers(invoice_text)}\n</invoice>"
    extraction = ex.to_extraction(client.json_answer(ex.SYSTEM, user, ex.SCHEMA, max_tokens=700), invoice_text)
    uid = extraction.issuer.uid
    uid = uid if uid and ex.PRINTED_UID.search(uid) else None
    return extraction.model_copy(update={"issuer": extraction.issuer.model_copy(update={"uid": uid})})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("variant", choices=list("ABCDEFGH"))
    parser.add_argument("--text-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--second-text-dir", type=Path)
    parser.add_argument("--ids", type=Path)
    parser.add_argument("--records", type=Path, default=Path("data/elsinore.sqlite"))
    parser.add_argument("--cache-dir", type=Path, default=Path(".cache/apertus"))
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    os.environ.update({name: value for name, value in dotenv_values().items() if value})
    variant = args.variant

    if args.ids:
        ids = [row["id"] for row in csv.DictReader(args.ids.open())]
    else:
        ids = sorted(path.stem for path in args.text_dir.glob("*.txt"))
    reader = ApertusClient(os.environ["LLM_NAME"], args.cache_dir)
    decider_model = os.environ["LLM_NAME"] if variant == "B" else os.environ.get("LLM_DECISION_NAME", os.environ["LLM_NAME"])
    decider = ApertusClient(decider_model, args.cache_dir)
    records = Records(args.records)
    decision_client = reader if variant in "GH" else decider
    extract = extract_without_reasks if variant == "E" else ex.extract

    def with_fallback(read, text):
        try:
            return read(reader, text)
        except ApertusAnswerError:
            return read(decider, text)

    def run_or_hold(invoice_id):
        try:
            return run(invoice_id)
        except ApertusAnswerError as error:
            print(f"{invoice_id}: held, {str(error)[:80]}", flush=True)
            return {"id": invoice_id, "extraction": ex.InvoiceExtraction(), "decision": "not_pay",
                    "apertus_reason": "pipeline error", "rules_fired": [], "seconds": 0.0}

    def run(invoice_id):
        start = time.perf_counter()
        text = (args.text_dir / f"{invoice_id}.txt").read_text()
        if variant == "F":
            extraction = with_fallback(extract, text)
            if extraction.total is not None and not is_printed_amount(extraction.total, text):
                extraction = extraction.model_copy(update={"total": None})
            totals = None
        elif variant == "G":
            with ThreadPoolExecutor(2) as reads:
                totals_read = reads.submit(with_fallback, tot.extract_totals, text)
                fields_read = reads.submit(with_fallback, extract, text)
                totals, extraction = totals_read.result(), fields_read.result()
            extraction = tot.without_unprinted_total(extraction, totals, text)
            extraction = tot.with_totals_subtotal(extraction, totals, text)
        else:
            totals = with_fallback(tot.extract_totals, text)
            extraction = tot.without_unprinted_total(with_fallback(extract, text), totals, text)
            extraction = tot.with_totals_subtotal(extraction, totals, text)
        if variant != "E":
            extraction = ex.with_reasked_iban(decider, extraction, text)
        if args.second_text_dir:
            extraction = with_printed_spelling(extraction, (args.second_text_dir / f"{invoice_id}.txt").read_text())
        sums = check_sums(totals) if totals else []
        if sums and variant != "D":
            sums = check_sums(tot.with_reported_amounts(tot.extract_totals(decider, text), extraction))
        hits = check(extraction, records) + sums
        if variant == "C":
            decision = "not_pay" if hits else "pay"
            reason = "; ".join(hit.rule for hit in hits) or "all controls passed"
        else:
            result = decide(decision_client, extraction, hits)
            decision, reason = result.decision, result.reason
        return {"id": invoice_id, "extraction": extraction, "decision": decision, "apertus_reason": reason,
                "rules_fired": [asdict(hit) for hit in hits], "seconds": time.perf_counter() - start}

    wall = time.perf_counter()
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(run_or_hold, ids))
    wall = time.perf_counter() - wall
    with args.out.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["id", "extraction", "disposition"])
        writer.writerows([r["id"], r["extraction"].model_dump_json(), r["decision"]] for r in results)
    with args.out.with_suffix(".reasons.jsonl").open("w") as reasons:
        for r in results:
            reasons.write(json.dumps({**r, "extraction": r["extraction"].model_dump(mode="json")}, ensure_ascii=False) + "\n")
    stats = {
        "variant": variant, "invoices": len(ids), "wall_seconds": round(wall, 1),
        "requests": {f"{model} {role}": n for (model, role), n in sorted(requests.items())},
        "new_calls": {f"{model} {role}": n for (model, role), n in sorted(new_calls.items())},
        "new_call_seconds": [[model, role, round(seconds, 2)] for (model, role), seconds in call_seconds],
        "invoice_seconds": sorted(round(r["seconds"], 2) for r in results),
    }
    args.out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=1))
    print(f"{variant} {args.out.name}: {len(ids)} invoices, {sum(new_calls.values())} new calls, {wall:.0f} s")



if __name__ == "__main__":
    main()
