"""Merge decoded Swiss QR fields into the reconciled extraction before validation."""

from datetime import date

from utils.constants import Currency

from .checks import RuleHit, bare_uid
from .printed import compact


def merge_qr(extraction, qr):
    hits = [RuleHit("qr_invalid", error) for error in qr["errors"]]
    printed = {}
    for key, encoded in qr["fields"].items():
        owner, attr = extraction, key
        if key in {"iban", "reference"}:
            owner = extraction.payment
        elif key == "issuer_uid":
            owner, attr = extraction.issuer, "uid"
        old = getattr(owner, attr)
        printed[key] = old.isoformat() if isinstance(old, date) else old
        value = encoded
        if key == "issued_on":
            value = date.fromisoformat(encoded)
        elif key == "currency":
            value = Currency(encoded)
        if key in {"iban", "reference"}:
            same = compact(old) == compact(value)
        elif key == "issuer_uid":
            same = bare_uid(old) == bare_uid(value)
        else:
            same = old == value
        if old is not None and not same:
            hits.append(RuleHit("qr_printed_mismatch", f"{key}: printed {old!s}; Swiss QR {encoded!s}"))
        setattr(owner, attr, value)
    return hits, printed
