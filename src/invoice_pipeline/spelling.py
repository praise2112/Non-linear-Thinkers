"""Reconcile the invoice number and issuer spelling from a second OCR's text.

LightOnOCR can autocorrect a printed typo ("Versoxi" to "Versoix"); PP-OCR copies what it sees.
"""

import unicodedata
from difflib import SequenceMatcher

from utils.models import InvoiceExtraction

from .extraction import INVOICE_LABEL, is_invoice_number

MIN_SIMILARITY = 0.85
LOOKALIKES = str.maketrans("I1|0’`", "lllo''")


def with_printed_spelling(extraction: InvoiceExtraction, second_text: str) -> InvoiceExtraction:
    issuer = extraction.issuer
    address = issuer.address.model_copy(update={
        "street": printed_spelling(issuer.address.street, second_text),
        "city": printed_spelling(issuer.address.city, second_text),
    })
    issuer = issuer.model_copy(update={"name": printed_spelling(issuer.name, second_text), "address": address})
    number = extraction.number
    if number and number not in second_text:
        lines = second_text.splitlines()
        labelled_lines = [line for i, line in enumerate(lines)
                          if INVOICE_LABEL.search(line) or (i and INVOICE_LABEL.search(lines[i - 1]))]
        printed = printed_spelling(number, "\n".join(labelled_lines))
        if is_invoice_number(printed, second_text):
            number = printed
    return extraction.model_copy(update={"issuer": issuer, "number": number})


def printed_spelling(value: str | None, second_text: str) -> str | None:
    """The run of as many words in second_text most similar to value, or value itself."""
    if not value or value in second_text:
        return value
    size = len(value.split())
    best, best_similarity = value, MIN_SIMILARITY
    for line in second_text.splitlines():
        words = line.replace("|", " ").split()
        for start in range(len(words) - size + 1):
            candidate = " ".join(words[start:start + size]).strip(",;:·")
            similarity = SequenceMatcher(None, value.lower(), candidate.lower()).ratio()
            if similarity > best_similarity:
                best, best_similarity = candidate, similarity
    adds_number = any(char.isdigit() for char in best) and not any(char.isdigit() for char in value)
    return value if adds_number or same_glyphs(best, value) else best


def same_glyphs(first: str, second: str) -> bool:
    """Equal up to case, accents, spacing, punctuation or glyphs OCR confuses (l and I), so a misread never wins."""
    return letters(first).lower() == letters(second).lower() or letters(first.translate(LOOKALIKES)) == letters(second.translate(LOOKALIKES))


def letters(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if char.isalnum())
