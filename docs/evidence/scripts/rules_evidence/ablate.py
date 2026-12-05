"""Switch each Apertus-output rule off, replay the 400 train invoices from the Apertus disk cache, score field by field.

Usage: uv run python explore/rules_evidence/ablate.py [rule ...]   (no rule: baseline check plus every rule)
A cache miss never calls the gateway: an extraction miss drops the row and is counted; a decision miss falls
back to "not_pay if any control failed" (the 8B follows the controls on every cached invoice) and is counted.
Writes explore/out/rules_evidence/ablation.json.
"""

import csv
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT / "repo"
sys.path.insert(0, str(REPO / "src"))
os.chdir(REPO)

from invoice_pipeline import extraction as ex  # noqa: E402
from invoice_pipeline import spelling as sp  # noqa: E402
from invoice_pipeline import totals as tt  # noqa: E402
from invoice_pipeline.checks import Records, check, check_sums  # noqa: E402
from invoice_pipeline.decision import decide  # noqa: E402
from invoice_pipeline.llm import ApertusAnswerError, ApertusClient  # noqa: E402
from utils.metric import Scorer  # noqa: E402
from utils.models import InvoiceExtraction  # noqa: E402

BAKE = ROOT / "explore/out/ocr_bakeoff"
SETS = {
    "bench80": (BAKE / "lighton4_hf", BAKE / "paddle_v6", ROOT / "explore/out/ocr_bakeoff_bench80.csv"),
    "heldout119": (BAKE / "heldout_lighton4", BAKE / "paddle_v6_heldout", ROOT / "explore/out/heldout120.csv"),
    "fresh201": (BAKE / "fresh_lighton4", BAKE / "paddle_v6_fresh", ROOT / "explore/out/fresh201.csv"),
}
CURRENT = ROOT / "explore/out/runs/v22_final/train400.csv"
OUT = ROOT / "explore/out/rules_evidence"


def keep_first(value, *rest):
    return value


# Each rule switched off: (module, attribute, replacement). The replacement keeps the Apertus answer as is.
RULES = {
    # checks that drop or re-ask
    "grounding_uid": [(ex, "extract", lambda client, text: extract_ungrounded_uid(client, text))],
    "grounding_reask": [
        (ex, "printed_number", lambda answer, text: ex.without_label(answer) if answer and ex.is_invoice_number(answer, text) else None),
        (ex, "reask_iban", lambda client, text: reask_iban_ungrounded(client, text)),
        (ex, "reask_issuer_address", lambda client, text: reask_address_ungrounded(client, text)),
        (ex, "reask_currency", lambda client, currency, text: reask_currency_ungrounded(client, currency, text)),
        (ex, "reask_country", lambda client, country, zip_code, text: reask_country_ungrounded(client, country, zip_code, text)),
        (ex, "due_from_terms", lambda client, issued, text: due_from_terms_ungrounded(client, issued, text)),
    ],
    "label_words": [(ex, "is_invoice_number", lambda number, text: bool(number) and not ex.labelled_only_as_order(number, text))],
    "leading_label": [(ex, "without_label", keep_first)],
    "order_numbers": [(ex, "labelled_only_as_order", lambda number, text: False)],
    "number_reask": [(ex, "reask_number", lambda client, rejected, text: None)],
    "column_number_reask": [(ex, "reask_column_number", lambda client, text: None)],
    "buyer_uid": [(ex, "to_extraction", lambda answer, text: to_extraction_keeping_buyer_uid(answer, text))],
    "buyer_address": [(ex, "is_buyer_address", lambda address: False)],
    "uid_reask": [(ex, "reask_uid", lambda client, uid, text: uid)],
    "currency": [(ex, "reask_currency", lambda client, currency, text: currency)],
    "country": [(ex, "reask_country", lambda client, country, zip_code, text: country)],
    "due_from_terms": [(ex, "due_from_terms", lambda client, issued, text: None)],
    "iban_shape": [(ex, "is_iban_shaped", lambda iban: bool(iban))],
    "iban_glued_tail": [(ex, "without_glued_tail", keep_first)],
    "iban_reask": [(ex, "reask_iban", lambda client, text: None)],
    "reference_shape": [(ex, "is_payment_reference", lambda reference: bool(reference))],
    # corrections from the printed text
    "uid_form": [(ex, "canonical_uid", keep_first)],
    "uid_printed_prefix": [(ex, "as_printed_uid", keep_first)],
    "legal_form_after_name": [(ex, "with_legal_form", keep_first)],
    "legal_form_lookalike": [(sp, "with_legal_form_reading", keep_first)],
    "ppocr_spelling": [(sp, "printed_spelling", keep_first)],
    "city_after_zip": [(sp, "city_after_zip", lambda zip_code, city, text: city)],
    "house_number_vote": [(sp, "voted_house_number", lambda streets, number, zip_code, texts: number)],
    "eircode_tail": [(ex, "with_eircode_tail", keep_first)],
    "totals_subtotal": [(tt, "with_totals_subtotal", keep_first)],
    "net_labelled_subtotal": [(tt, "is_labelled_net", lambda amount, text: False)],
    "net_total_closing": [(tt, "with_net_total_subtotal", keep_first)],
    "unprinted_total": [(tt, "without_unprinted_total", keep_first)],
}


class CacheMiss(Exception):
    pass


class CachedClient(ApertusClient):
    """The real client's cache lookup; a miss raises instead of calling the gateway."""

    def __init__(self, model, cache_dir):
        self.model, self.cache_dir, self.gateway_calls, self.tokens = model, cache_dir, 0, 0
        self.client = self

    @property
    def chat(self):
        raise CacheMiss(self.model)


def make_runner(rule):
    env = {key: value for key, value in dotenv_values(ROOT / ".env").items() if value}
    cache = REPO / ".cache/apertus"
    reader = CachedClient(env["LLM_NAME"], cache)
    second_reader = CachedClient(env["LLM_SECOND_READER_NAME"], cache)
    records = Records(REPO / "data/elsinore.sqlite")

    def with_fallback(read, text):
        try:
            return read(reader, text)
        except ApertusAnswerError:
            return read(second_reader, text)

    def run(invoice_id, text_dir, second_dir):
        REASK_MISSES.names = []
        text = (text_dir / f"{invoice_id}.txt").read_text()
        totals = with_fallback(tt.extract_totals, text)
        extraction = tt.without_unprinted_total(with_fallback(ex.extract, text), totals, text)
        extraction = tt.with_net_total_subtotal(tt.with_totals_subtotal(extraction, totals, text), text)
        extraction = ex.with_reasked_iban(second_reader, extraction, text)
        extraction = sp.with_printed_spelling(extraction, (second_dir / f"{invoice_id}.txt").read_text(), text)
        sums = check_sums(totals, text)
        if sums:
            sums = check_sums(tt.with_reported_amounts(tt.extract_totals(second_reader, text), extraction), text)
        hits = check(extraction, records) + sums
        try:
            try:
                decision, fallback = decide(reader, extraction, hits).decision, False
            except ApertusAnswerError:
                decision, fallback = decide(second_reader, extraction, hits).decision, False
        except CacheMiss:
            decision, fallback = ("not_pay" if hits else "pay"), True
        return invoice_id, extraction, decision, fallback, list(REASK_MISSES.names)

    return run


def read_rows(path):
    with open(path) as stream:
        return {row["id"]: (InvoiceExtraction.model_validate_json(row["extraction"]), row["disposition"])
                for row in csv.DictReader(stream)}


def jobs():
    found = []
    for text_dir, second_dir, ids in SETS.values():
        found += [(row["id"], text_dir, second_dir) for row in csv.DictReader(open(ids))]
    return found


def replay(rule):
    """Results per invoice id with the rule switched off (None: everything on)."""
    run = make_runner(rule)

    def safe(job):
        try:
            return run(*job)
        except CacheMiss:
            return job[0], None, None, False, []

    with ExitStack() as stack:
        for module, name, replacement in RULES.get(rule, []):
            stack.enter_context(mock.patch.object(module, name, replacement))
        if rule is not None:
            for name in REASKS:
                stack.enter_context(mock.patch.object(ex, name, tolerant(name, getattr(ex, name))))
        with ThreadPoolExecutor(8) as pool:
            return {result[0]: result[1:] for result in pool.map(safe, jobs())}


def extract_ungrounded_uid(client, invoice_text):
    """extract() with the UID kept even when the text never prints its digits (copy of extract, that test removed)."""
    grounded = REAL["extract"](client, invoice_text)
    raw = ex.to_extraction(client.json_answer(ex.SYSTEM, f"<invoice>\n{ex.neutralize_markers(invoice_text)}\n</invoice>",
                                              ex.SCHEMA, max_tokens=700), invoice_text)
    uid = ex.reask_uid(client, raw.issuer.uid, invoice_text)
    uid = ex.canonical_uid(uid) if uid and ex.PRINTED_UID.search(uid) else None
    return grounded.model_copy(update={"issuer": grounded.issuer.model_copy(update={"uid": uid})})


def reask_iban_ungrounded(client, invoice_text):
    lines = ex.matching_lines(invoice_text, ex.PRINTED_IBAN.search)
    if not lines:
        return None
    answer = ex.clean(client.json_answer(ex.IBAN_SYSTEM, ex.lines_prompt(lines), ex.IBAN_SCHEMA, max_tokens=60).get("iban"))
    return ex.without_glued_tail(answer) if ex.is_iban_shaped(answer) else None


def reask_address_ungrounded(client, invoice_text):
    user = f"<invoice>\n{ex.neutralize_markers(invoice_text)}\n</invoice>"
    answer = client.json_answer(ex.ADDRESS_SYSTEM, user, ex.ADDRESS_SCHEMA, max_tokens=120)
    text = {name: ex.clean(answer.get(name)) for name in ex.ADDRESS_FIELDS}
    country = (text["country"] or "").upper()
    address = ex.ExtractedAddress(street=text["street"], house_number=text["house_number"], zip=text["zip"], city=text["city"],
                                  country=ex.Country(country) if country in ex.Country.__members__ else None)
    return ex.ExtractedAddress() if ex.is_buyer_address(address) else address


def reask_currency_ungrounded(client, currency, invoice_text):
    printed = ex.printed_currencies(invoice_text)
    if not printed or currency in printed:
        return currency
    lines = ex.matching_lines(invoice_text, lambda line: any(sign.search(line) for sign in ex.CURRENCY_SIGNS.values()))
    answer = ex.clean(client.json_answer(ex.CURRENCY_SYSTEM, ex.lines_prompt(lines), ex.CURRENCY_SCHEMA, max_tokens=20).get("currency"))
    return ex.Currency(answer) if answer in ex.Currency.__members__ else currency


def reask_country_ungrounded(client, country, zip_code, invoice_text):
    if not zip_code:
        return country
    pattern = ex.re.compile(r"\b([A-Z]{1,3})-" + ex.re.escape(zip_code) + r"\b")
    prefixed = {ex.POSTAL_PREFIX.get(prefix) for prefix in pattern.findall(invoice_text)} - {None}
    if len(prefixed) != 1 or country in prefixed:
        return country
    lines = ex.matching_lines(invoice_text, lambda line: zip_code in line)
    answer = (ex.clean(client.json_answer(ex.COUNTRY_SYSTEM, ex.lines_prompt(lines), ex.COUNTRY_SCHEMA, max_tokens=20).get("country")) or "").upper()
    return ex.Country(answer) if answer in ex.Country.__members__ else country


def due_from_terms_ungrounded(client, issued_on, invoice_text):
    lines = ex.matching_lines(invoice_text, ex.PAYMENT_TERMS.search)
    if issued_on is None or not lines:
        return None
    days = client.json_answer(ex.TERMS_SYSTEM, ex.lines_prompt(lines), ex.TERMS_SCHEMA, max_tokens=20).get("days")
    return issued_on + ex.timedelta(days=days) if isinstance(days, int) else None


def to_extraction_keeping_buyer_uid(answer, invoice_text):
    extraction = REAL["to_extraction"](answer, invoice_text)
    uid = ex.clean(answer.get("issuer_uid"))
    if not ex.is_buyer_uid(uid):
        return extraction
    return extraction.model_copy(update={"issuer": extraction.issuer.model_copy(update={"uid": ex.as_printed_uid(uid, invoice_text)})})


REAL = {"extract": ex.extract, "to_extraction": ex.to_extraction}
# A re-ask whose rule-off prompt is not cached answers "nothing new": it returns what it was given.
REASKS = {
    "reask_number": lambda client, rejected, text: None,
    "reask_column_number": lambda client, text: None,
    "reask_uid": lambda client, uid, text: uid,
    "reask_currency": lambda client, currency, text: currency,
    "due_from_terms": lambda client, issued, text: None,
    "reask_country": lambda client, country, zip_code, text: country,
    "reask_issuer_address": lambda client, text: ex.ExtractedAddress(),
    "reask_iban": lambda client, text: None,
}
REASK_MISSES = threading.local()


def tolerant(name, function):
    def call(*args):
        try:
            return function(*args)
        except CacheMiss:
            REASK_MISSES.names.append(name)
            return REASKS[name](*args)
    return call


def field_scores(truth, predicted):
    return {field.value: score for field, score in Scorer.score_extraction(truth, predicted).field_scores.items()}


def compare(truth, on, off):
    """Per rule: rows the rule changes, rows it fixes and rows it breaks (rule on versus off), field by field."""
    report = {"rows_changed": 0, "rows_fixed": 0, "rows_broken": 0, "decisions_fixed": 0, "decisions_broken": 0,
              "extraction_misses": 0, "decision_fallbacks": 0, "reask_miss_rows": 0, "fixed": [], "broken": [], "reask_misses": []}
    for invoice_id, (true_extraction, true_decision) in truth.items():
        on_extraction, on_decision = on[invoice_id][:2]
        off_extraction, off_decision, fallback, reask_misses = off[invoice_id]
        if off_extraction is None:
            report["extraction_misses"] += 1
            continue
        report["decision_fallbacks"] += fallback
        if reask_misses:
            report["reask_miss_rows"] += 1
            report["reask_misses"].append(f"{invoice_id} {','.join(reask_misses)}")
        if off_extraction.model_dump() == on_extraction.model_dump() and off_decision == on_decision:
            continue
        report["rows_changed"] += 1
        on_scores, off_scores = field_scores(true_extraction, on_extraction), field_scores(true_extraction, off_extraction)
        better = [field for field in on_scores if on_scores[field] > off_scores[field]]
        worse = [field for field in on_scores if on_scores[field] < off_scores[field]]
        if on_decision != off_decision:
            (better if on_decision == true_decision else worse).append("decision" + (" (fallback)" if fallback else ""))
            report["decisions_fixed" if on_decision == true_decision else "decisions_broken"] += 1
        report["rows_fixed"] += bool(better)
        report["rows_broken"] += bool(worse)
        report["fixed"] += [f"{invoice_id} {' '.join(better)}"] if better else []
        report["broken"] += [f"{invoice_id} {' '.join(worse)}"] if worse else []
    return report


def main():
    truth = read_rows(ROOT / "data/train.csv")
    current = read_rows(CURRENT)
    on = replay(None)
    mismatched = [invoice_id for invoice_id in truth
                  if on[invoice_id][0] is None or on[invoice_id][0].model_dump() != current[invoice_id][0].model_dump()
                  or on[invoice_id][1] != current[invoice_id][1]]
    print("baseline replay misses", sum(on[i][0] is None for i in truth), "rows differing from v22_final", mismatched)
    OUT.mkdir(parents=True, exist_ok=True)
    results = {"baseline_mismatches": mismatched}
    for rule in sys.argv[1:] or list(RULES):
        report = compare(truth, on, replay(rule))
        results[rule] = report
        print(rule, json.dumps(report), flush=True)
    (OUT / ("ablation.json" if not sys.argv[1:] else "ablation_partial.json")).write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
