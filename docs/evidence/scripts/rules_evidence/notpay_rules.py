"""How often each not_pay rule in checks.py fires on the 400 train invoices, per true label, and the sums gaps.

Usage: uv run python explore/rules_evidence/notpay_rules.py
Runs the checks on the current extractions (v22_final train400). The totals reads come from the Apertus disk
cache; a miss never calls the gateway and is counted.
"""

import csv
import json
from contextlib import ExitStack
from unittest import mock
import os
import sys
from collections import Counter
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT / "repo"
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).parent))
os.chdir(REPO)

from ablate import SETS, CacheMiss, CachedClient, read_rows  # noqa: E402
from invoice_pipeline import checks as checks_module  # noqa: E402
from invoice_pipeline import totals as totals_module  # noqa: E402
from invoice_pipeline.checks import ROUNDING, Records, check, check_sums, printed_at_zero_rate  # noqa: E402
from invoice_pipeline.llm import ApertusAnswerError  # noqa: E402
from invoice_pipeline.totals import extract_totals, with_reported_amounts  # noqa: E402

CURRENT = ROOT / "explore/out/runs/v22_final/train400.csv"


def sums_gaps(totals, invoice_text):
    """The gap of each printed sum, in cents rounded: VAT lines, subtotal plus VAT, VAT bases."""
    gaps = [abs(line.base * line.rate / 100 - line.amount) for line in totals.vat_lines
            if None not in (line.rate, line.base, line.amount)]
    if totals.subtotal is not None and totals.total is not None and totals.vat_lines:
        gaps.append(abs(totals.subtotal + sum(line.amount for line in totals.vat_lines) - totals.total))
    bases = [line.base for line in totals.vat_lines if line.base is not None]
    if totals.subtotal is not None and bases and len(bases) == len(totals.vat_lines):
        shortfall = totals.subtotal - sum(bases)
        gaps.append(0.0 if printed_at_zero_rate(shortfall, invoice_text) else abs(shortfall))
    return [round(gap, 2) for gap in gaps]


def sums_fire(reader, second_reader, extraction, text, switched_off=None):
    """Whether the pipeline's sums check fires, with one of its safeguards switched off."""
    with ExitStack() as stack:
        if switched_off == "zero_rate_base":
            stack.enter_context(mock.patch.object(checks_module, "printed_at_zero_rate", lambda amount, text: False))
        if switched_off == "rate_tenfold":
            stack.enter_context(mock.patch.object(totals_module, "MAX_VAT_RATE", float("inf")))
        try:
            totals = extract_totals(reader, text)
        except ApertusAnswerError:
            totals = extract_totals(second_reader, text)
        sums = check_sums(totals, text)
        if sums and switched_off != "second_read":
            second = extract_totals(second_reader, text)
            sums = check_sums(second if switched_off == "reported_amounts" else with_reported_amounts(second, extraction), text)
        return bool(sums)


def main():
    env = {key: value for key, value in dotenv_values(ROOT / ".env").items() if value}
    reader = CachedClient(env["LLM_NAME"], REPO / ".cache/apertus")
    second_reader = CachedClient(env["LLM_SECOND_READER_NAME"], REPO / ".cache/apertus")
    records = Records(REPO / "data/elsinore.sqlite")
    truth = read_rows(ROOT / "data/train.csv")
    current = read_rows(CURRENT)
    texts = {row["id"]: text_dir / f"{row['id']}.txt" for text_dir, _, ids in SETS.values() for row in csv.DictReader(open(ids))}

    fires = Counter()
    misses = []
    gaps = {"pay": [], "not_pay": []}
    any_hit = Counter()
    for invoice_id, (_, label) in truth.items():
        extraction = current[invoice_id][0]
        text = texts[invoice_id].read_text()
        hits = check(extraction, records)
        try:
            try:
                totals = extract_totals(reader, text)
            except ApertusAnswerError:
                totals = extract_totals(second_reader, text)
            sums = check_sums(totals, text)
            first_gaps = sums_gaps(totals, text)
            if sums:
                confirmed = with_reported_amounts(extract_totals(second_reader, text), extraction)
                sums = check_sums(confirmed, text)
                if not sums:
                    fires[("sums_wrong: first read only, dropped by the 70B re-read", label)] += 1
                    first_gaps = sums_gaps(confirmed, text)
        except CacheMiss:
            misses.append(invoice_id)
            continue
        hits += sums
        other_rules = {hit.rule for hit in hits if hit.rule != "sums_wrong"}
        for safeguard in ("second_read", "reported_amounts", "zero_rate_base", "rate_tenfold"):
            fired = sums_fire(reader, second_reader, extraction, text, safeguard)
            if fired:
                fires[(f"sums_wrong without {safeguard}", label)] += 1
            if (fired or bool(other_rules)) != bool(hits):
                fires[(f"decision flips without {safeguard}", label)] += 1
        rules = {hit.rule for hit in hits}
        if len(rules) == 1:
            fires[(f"{rules.pop()} (only rule firing)", label)] += 1
        gaps[label].append((max(first_gaps, default=0.0), invoice_id, bool(sums)))
        for rule in {hit.rule for hit in hits}:
            fires[(rule, label)] += 1
        for hit in hits:
            detail = hit.rule
            if hit.rule == "missing_field":
                detail += ": " + hit.evidence.removeprefix("no ").removesuffix(" printed")
            if hit.rule == "blacklisted":
                detail += ": " + hit.evidence.split()[0]
            if hit.rule == "sums_wrong":
                detail += ": " + ("VAT line" if hit.evidence.startswith("VAT ") and "of" in hit.evidence
                                  else "subtotal + VAT vs total" if hit.evidence.startswith("subtotal")
                                  else "VAT bases vs subtotal")
            if detail != hit.rule:
                fires[(detail, label)] += 1
        any_hit[(bool(hits), label)] += 1

    labels = Counter(label for _, label in truth.values())
    print("cache misses", len(misses), misses)
    print("labels", dict(labels))
    print("invoices with any hit:", {f"{'hit' if hit else 'no hit'} {label}": count for (hit, label), count in any_hit.items()})
    for rule in sorted({rule for rule, _ in fires}):
        print(f"{rule:55s} not_pay {fires[(rule, 'not_pay')]:4d}   pay {fires[(rule, 'pay')]:4d}")
    honest = sorted(gaps["pay"], reverse=True)
    flagged = sorted(gap for gap in gaps["not_pay"] if gap[2])
    print(f"ROUNDING = {ROUNDING}")
    print("largest sums gaps on pay invoices:", honest[:5])
    print("pay invoices with a gap above 0.01:", sum(gap[0] > 0.01 for gap in honest))
    print("smallest sums gaps on not_pay invoices the sums check flags:", flagged[:5])
    print("largest sums gaps on not_pay invoices the sums check passes:", sorted((g for g in gaps["not_pay"] if not g[2]), reverse=True)[:5])
    out = ROOT / "explore/out/rules_evidence/notpay_rules.json"
    out.write_text(json.dumps({"fires": {f"{rule} | {label}": count for (rule, label), count in fires.items()},
                               "pay_gaps_top": honest[:10], "flagged_gaps_bottom": flagged[:10], "misses": misses}, indent=1))


if __name__ == "__main__":
    main()
