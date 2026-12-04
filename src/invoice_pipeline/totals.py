"""Printed VAT summary used by the arithmetic controls."""

from dataclasses import dataclass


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
