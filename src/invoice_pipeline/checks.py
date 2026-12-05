"""Deterministic checks of an extraction against Elsinore's records: the rules each not_pay breaks."""

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from utils.models import InvoiceExtraction

from .extraction import PRINTED_IBAN, PRINTED_UID, digits, without_glued_tail
from .printed import (
    compact,
    iban_checksum_ok,
    is_printed_amount,
    is_printed_code,
    reference_checksum_ok,
)
from .totals import TotalsBlock

ROUNDING = 0.06  # two printed amounts closer than this count as equal (rounding to the cent)
ZERO_RATE = re.compile(r"(?<![\d.,])0(?:[.,]0+)?\s?%")


@dataclass(frozen=True)
class RuleHit:
    rule: str
    evidence: str


def bare_uid(uid: str | None) -> str:
    """CHE and the 9 digits when a Swiss UID is in it, so OCR punctuation cannot hide a known vendor."""
    swiss = PRINTED_UID.search(uid or "")
    if swiss:
        return "CHE" + digits(swiss.group())
    return compact(re.sub(r"\s*(MWST|TVA|IVA|VAT)\.?\s*$", "", uid or "", flags=re.IGNORECASE))


class Records:
    """Elsinore's vendors, blacklist and paid invoices, indexed for lookups."""

    def __init__(self, sqlite_path: Path):
        with sqlite3.connect(sqlite_path) as connection:
            connection.row_factory = sqlite3.Row
            vendors = [dict(row) for row in connection.execute("select * from vendors")]
            blacklist = [dict(row) for row in connection.execute("select * from blacklist")]
            paid = connection.execute("select vendor_key, invoice_number from paid_invoices").fetchall()
        self.vendor_by_uid = {bare_uid(vendor["uid"]): vendor for vendor in vendors}
        self.blacklist_by = {
            "UID": {bare_uid(entry["uid"]): entry for entry in blacklist if entry["uid"]},
            "IBAN": {compact(entry["iban"]): entry for entry in blacklist if entry["iban"]},
            "name": {entry["name"].strip().lower(): entry for entry in blacklist if entry["name"]},
        }
        self.paid = {(vendor_key, compact(number)) for vendor_key, number in paid}


def check(extraction: InvoiceExtraction, records: Records) -> list[RuleHit]:
    """Every rule the invoice breaks, each with the printed value that breaks it."""
    uid = bare_uid(extraction.issuer.uid)
    iban = compact(extraction.payment.iban)
    name = (extraction.issuer.name or "").strip().lower()
    vendor = records.vendor_by_uid.get(uid)
    hits = []

    for field, value in (("issuer UID", uid), ("invoice number", extraction.number),
                         ("total", extraction.total), ("IBAN", iban)):
        if value is None or value == "":
            hits.append(RuleHit("missing_field", f"no {field} printed"))
    if uid and vendor is None:
        hits.append(RuleHit("uid_unknown", f"UID {extraction.issuer.uid} is not in vendors"))
    if vendor and extraction.number and (vendor["vendor_key"], compact(extraction.number)) in records.paid:
        hits.append(RuleHit("already_paid", f"vendor {vendor['vendor_key']} invoice {extraction.number} is in paid_invoices"))
    for field, key in (("UID", uid), ("IBAN", iban), ("name", name)):
        entry = records.blacklist_by[field].get(key) if key else None
        if entry:
            hits.append(RuleHit("blacklisted", f"{field} matches blacklist entry {entry['name']} ({entry['reason']})"))
    if vendor and vendor["iban"] and iban and iban != compact(vendor["iban"]):
        hits.append(RuleHit("iban_mismatch", f"printed IBAN {iban} differs from the vendor record {vendor['iban']}"))
    if iban and not iban_checksum_ok(iban):
        hits.append(RuleHit("iban_checksum", f"IBAN {iban} fails the mod-97 check"))
    reference = compact(extraction.payment.reference)
    if reference and not reference_checksum_ok(reference):
        hits.append(RuleHit("reference_checksum", f"payment reference {reference} fails its check digits"))
    if extraction.issued_on and extraction.due_on and extraction.due_on < extraction.issued_on:
        hits.append(RuleHit("due_before_issue", f"due {extraction.due_on} is before the issue date {extraction.issued_on}"))
    return hits


def check_qr(extraction: InvoiceExtraction, payloads: list[dict], texts: tuple[str, ...]) -> list[RuleHit]:
    """A QR value that differs from the field read, when every OCR text prints that read (so it is no misread)."""
    printed = {"iban": extraction.payment.iban, "amount": extraction.total,
               "currency": extraction.currency, "reference": extraction.payment.reference}
    hits = []
    for payload in payloads:
        for field, encoded in payload.items():
            read = printed[field]
            if encoded is None or read is None:
                continue
            if field == "amount":
                differs = round(encoded, 2) != round(read, 2)
                confirmed = all(is_printed_amount(read, text) for text in texts)
            else:
                differs = compact(encoded) != compact(read)
                confirmed = all(is_printed_code(read, text) for text in texts)
            if differs and confirmed:
                hits.append(RuleHit("qr_mismatch", f"QR code {field} {encoded} differs from the printed {read}"))
    return hits


def check_printed_ibans(extraction: InvoiceExtraction, records: Records, payloads: list[dict],
                        texts: tuple[str, ...]) -> list[RuleHit]:
    """Several valid IBANs printed, and the one read is neither the vendor's on file nor one in a QR code."""
    iban = compact(extraction.payment.iban)
    printed = {compact(without_glued_tail(match.group())) for text in texts for match in PRINTED_IBAN.finditer(text)}
    valid = sorted(candidate for candidate in printed if iban_checksum_ok(candidate))
    vendor = records.vendor_by_uid.get(bare_uid(extraction.issuer.uid)) or {}
    confirmed = {compact(vendor.get("iban"))} | {compact(payload.get("iban")) for payload in payloads}
    if not iban or len(valid) < 2 or iban in confirmed:
        return []
    return [RuleHit("iban_unconfirmed", f"the invoice prints {len(valid)} valid IBANs ({', '.join(valid)}) and "
                                        f"neither the vendor record nor a QR code confirms the IBAN read {iban}")]


def printed_at_zero_rate(amount: float, invoice_text: str) -> bool:
    """A base the totals read left out, printed on a 0 % VAT line or table row, so the bases do add up."""
    rows = re.sub(r"<tr\b[^>]*>.*?</tr>", lambda row: " ".join(row.group().split()), invoice_text, flags=re.DOTALL)
    return amount > 0 and any(ZERO_RATE.search(line) and is_printed_amount(amount, line) for line in rows.splitlines())


def check_sums(totals: TotalsBlock, invoice_text: str = "") -> list[RuleHit]:
    """The printed arithmetic: each VAT line is rate x base, and subtotal plus VAT is the total."""
    hits = []
    for line in totals.vat_lines:
        if line.rate is not None and line.base is not None and line.amount is not None:
            expected = line.base * line.rate / 100
            if abs(expected - line.amount) > ROUNDING:
                hits.append(RuleHit("sums_wrong", f"VAT {line.rate}% of {line.base:.2f} is {expected:.2f}, printed {line.amount:.2f}"))
    if totals.subtotal is not None and totals.total is not None and totals.vat_lines:
        vat = sum(line.amount for line in totals.vat_lines if line.amount is not None)
        if abs(totals.subtotal + vat - totals.total) > ROUNDING:
            hits.append(RuleHit("sums_wrong", f"subtotal {totals.subtotal:.2f} + VAT {vat:.2f} = {totals.subtotal + vat:.2f}, printed total {totals.total:.2f}"))
    bases = [line.base for line in totals.vat_lines if line.base is not None]
    complete_bases = bases and len(bases) == len(totals.vat_lines)
    shortfall = totals.subtotal - sum(bases) if totals.subtotal is not None and complete_bases else 0
    if abs(shortfall) > ROUNDING and not printed_at_zero_rate(shortfall, invoice_text):
        hits.append(RuleHit("sums_wrong", f"VAT bases add up to {sum(bases):.2f}, printed subtotal {totals.subtotal:.2f}"))
    return hits
