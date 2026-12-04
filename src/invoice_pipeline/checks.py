"""Deterministic checks of an extraction against Elsinore's records: the rules each not_pay breaks."""

import re
import sqlite3
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from utils.models import InvoiceExtraction

from .extraction import PRINTED_UID, digits
from .printed import compact, iban_checksum_ok, mod97_ok
from .totals import TotalsBlock

ROUNDING = Decimal("0.06")


@dataclass(frozen=True)
class RuleHit:
    rule: str
    evidence: str
    reread_fields: tuple[str, ...] = ()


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
                         ("total", extraction.total), ("IBAN", iban), ("currency", extraction.currency),
                         ("issue date", extraction.issued_on), ("due date", extraction.due_on),
                         ("subtotal", extraction.subtotal)):
        if value is None or value == "":
            hits.append(RuleHit("missing_field", f"no {field} printed"))
    if uid:
        printed = re.sub(r"\s+(MWST|TVA|IVA|VAT)\.?$", "", extraction.issuer.uid.strip(), flags=re.IGNORECASE)
        if not PRINTED_UID.fullmatch(printed):
            hits.append(RuleHit("uid_format", f"Invalid CHE UID {printed}", ("issuer_uid",)))
        else:
            weights = (5, 4, 3, 2, 7, 6, 5, 4, 1)
            if sum(int(d) * w for d, w in zip(digits(printed), weights)) % 11:
                hits.append(RuleHit("uid_checksum", f"UID {printed} fails mod 11", ("issuer_uid",)))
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
        hits.append(RuleHit("iban_checksum", f"IBAN {iban} fails the mod-97 check", ("iban",)))
    reference = compact(extraction.payment.reference)
    if reference and not reference_ok(reference):
        hits.append(RuleHit("reference_checksum", f"Invalid payment reference {reference}", ("reference",)))
    if extraction.issued_on and extraction.due_on and extraction.due_on < extraction.issued_on:
        hits.append(RuleHit("date_order", "Due date precedes issue date"))
    return hits


def reference_ok(value: str) -> bool:
    if re.fullmatch(r"RF[0-9]{2}[A-Z0-9]{1,21}", value):
        return mod97_ok(value)
    if not re.fullmatch(r"[0-9]{27}", value):
        return False
    carry = 0
    table = (0, 9, 4, 6, 8, 2, 7, 1, 3, 5)
    for digit in value:
        carry = table[(carry + int(digit)) % 10]
    return carry == 0


def check_sums(totals: TotalsBlock) -> list[RuleHit]:
    """The printed arithmetic: each VAT line is rate x base, and subtotal plus VAT is the total."""
    hits = []
    def compare(actual, expected, fields, label):
        if abs(actual - expected) > ROUNDING:
            hits.append(RuleHit("sums_wrong", f"{label}: expected {expected:.2f}, printed {actual:.2f}", tuple(fields)))

    for i, line in enumerate(totals.vat_lines):
        if line.amount is None:
            hits.append(RuleHit("missing_field", f"VAT summary row {i + 1} has no readable tax amount"))
        if None not in (line.rate, line.base, line.amount):
            rate, base, amount = (Decimal(str(x)) for x in (line.rate, line.base, line.amount))
            compare(amount, base * rate / 100, [f"vat_{i}_{k}" for k in ("rate", "base", "amount")], f"VAT row {i+1}")
    if totals.subtotal is not None:
        subtotal = Decimal(str(totals.subtotal))
        if totals.total is not None and all(line.amount is not None for line in totals.vat_lines):
            vat = sum(Decimal(str(line.amount)) for line in totals.vat_lines)
            fields = [f"vat_{i}_amount" for i in range(len(totals.vat_lines))]
            compare(Decimal(str(totals.total)), subtotal + vat, ["subtotal", "total", *fields], "Subtotal plus VAT")
        if totals.vat_lines and all(line.base is not None for line in totals.vat_lines):
            bases = sum(Decimal(str(line.base)) for line in totals.vat_lines)
            compare(subtotal, bases, ["subtotal", *(f"vat_{i}_base" for i in range(len(totals.vat_lines)))], "VAT bases")
    return hits
