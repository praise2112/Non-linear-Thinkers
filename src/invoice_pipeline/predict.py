"""One invoice from its OCR text to a decision: Apertus reads, code checks, Apertus decides.

The batch run (`python -m invoice_pipeline`) and the demo server both call predict, so they give the
same answers for the same texts.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

from .checks import Records, check, check_printed_ibans, check_qr, check_sums
from .decision import decide, decide_by_code, explain_holds
from .extraction import extract, with_reasked_iban
from .llm import ApertusClient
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


def ignore(stage: str, value: object):
    pass


def predict(
    invoice_id: str,
    text: str,
    second_text: Callable[[], str | None],
    qr_payloads: Callable[[], list[dict] | None],
    reader: ApertusClient,
    records: Records,
    report: Callable[[str, object], None] = ignore,
    rules_off: frozenset[str] = frozenset(),
    decider: str = "apertus",
) -> dict:
    """second_text and qr_payloads are fetched only when first needed, so the two Apertus reads start on the LightOnOCR
    text alone. report gets each stage's result; rules_off drops those rules' hits; decider is apertus, code, or explain_holds (code decides, Apertus words holds)."""
    with ThreadPoolExecutor(1) as side:
        fields = side.submit(extract, reader, text)
        totals_answer = read_totals(reader, text)
        totals = to_totals(totals_answer, text)
        report("totals_read", totals)
        extraction = fields.result()
    report("fields_read", extraction)
    extraction = without_unprinted_total(extraction, totals, text)
    extraction = with_net_total_subtotal(with_totals_subtotal(extraction, totals, text), text)
    extraction = with_summed_bases_subtotal(extraction, totals, text)
    extraction = with_reasked_iban(reader, extraction, text)
    texts = (text,)
    printed_second = second_text()
    if printed_second is not None:
        extraction = with_printed_spelling(extraction, printed_second, text)
        texts += (printed_second,)
    report("extraction", extraction)
    sums = check_sums(totals, text)
    if sums:
        rechecked = with_reported_amounts(reread_totals(reader, text, totals_answer), extraction)
        report("totals_rechecked", rechecked)
        sums = check_sums(rechecked, text)
    hits = check(extraction, records) + sums
    payloads = qr_payloads() or []
    hits += check_qr(extraction, payloads, texts) + check_printed_ibans(extraction, records, payloads, texts)
    hits = [hit for hit in hits if hit.rule not in rules_off]
    report("checks", hits)
    if decider == "code":
        decision = decide_by_code(hits)
    elif decider == "explain_holds":
        decision = explain_holds(reader, extraction, hits)
    else:
        decision = decide(reader, extraction, hits)
    report("decision", decision)
    return {"id": invoice_id, "extraction": extraction, "decision": decision.decision,
            "apertus_reason": decision.reason, "rules_fired": [asdict(hit) for hit in hits]}
