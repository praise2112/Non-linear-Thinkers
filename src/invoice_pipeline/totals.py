"""Printed VAT summary used by the arithmetic controls."""

import re
from dataclasses import dataclass
from decimal import Decimal

from .printed import parse_amount


@dataclass(frozen=True)
class VatLine:
    rate: float | None
    base: float | None
    amount: float | None


@dataclass(frozen=True)
class TotalsBlock:
    subtotal: float | None
    vat_lines: list[VatLine]
    total: float | None


SUBTOTAL_ROW = re.compile(
    r"(?:net total|subtotal|total excl\. VAT|total HT|sous-total|zwischensumme|imponibile)"
    r"\s*[:|]?\s*(?:(?:CHF|EUR|€)\s*)?"
    r"(?P<amount>-?\d(?:[\d.,'’ ]*\d)?)(?:\s*(?:CHF|EUR|€))?",
    re.IGNORECASE,
)


def reconcile_subtotal(subtotal: float | None, lines: list[VatLine], text: str) -> float | None:
    """Resolve a single VAT base copied as the subtotal using a printed net-total row."""
    bases = [line.base for line in lines]
    if len(bases) < 2 or None in bases or subtotal not in bases:
        return subtotal
    combined = sum(Decimal(str(base)) for base in bases)
    if combined == Decimal(str(subtotal)):
        return subtotal

    # Keep table cells on their own row so a label cannot claim a neighbouring row's amount.
    def flatten_row(match: re.Match) -> str:
        return "\n" + " ".join(re.sub(r"<[^>]+>", " ", match[1]).split()) + "\n"

    plain = re.sub(r"<tr\b[^>]*>(.*?)</tr>", flatten_row, text, flags=re.I | re.S)
    amounts = set()
    for row in plain.splitlines():
        match = SUBTOTAL_ROW.fullmatch(row.replace("*", "").strip().strip("|").strip())
        if match:
            amounts.add(parse_amount(match["amount"]))
    return float(combined) if amounts == {float(combined)} else subtotal
