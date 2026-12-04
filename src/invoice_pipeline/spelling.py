"""Restore the printed spelling of the issuer's name, street and city from a second OCR's text.

LightOnOCR can autocorrect a printed typo ("Versoxi" to "Versoix"); PP-OCR copies what it sees.
"""

import unicodedata
from difflib import SequenceMatcher

from utils.models import InvoiceExtraction

MIN_SIMILARITY = 0.85
LOOKALIKES = str.maketrans("I1|0’`", "lllo''")


def with_printed_spelling(extraction: InvoiceExtraction, second_text: str) -> InvoiceExtraction:
    issuer = extraction.issuer
    address = issuer.address.model_copy(update={
        "street": printed_spelling(issuer.address.street, second_text),
        "city": printed_spelling(issuer.address.city, second_text),
    })
    issuer = issuer.model_copy(update={"name": printed_spelling(issuer.name, second_text), "address": address})
    return extraction.model_copy(update={"issuer": issuer})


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
