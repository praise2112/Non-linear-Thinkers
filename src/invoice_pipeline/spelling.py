"""Reconcile the invoice number and issuer spelling from a second OCR's text.

LightOnOCR can autocorrect a printed typo ("Versoxi" to "Versoix"); PP-OCR copies what it sees.
"""

import re
import unicodedata
from difflib import SequenceMatcher

from utils.models import InvoiceExtraction

from .extraction import ENDS_WITH_LEGAL_FORM, INVOICE_LABEL, is_invoice_number

MIN_SIMILARITY = 0.85
LOOKALIKES = str.maketrans("I1|0’`", "lllo''")


def with_printed_spelling(extraction: InvoiceExtraction, second_text: str, reading_text: str = "") -> InvoiceExtraction:
    issuer = extraction.issuer
    city = issuer.address.city
    house = issuer.address.house_number
    if issuer.address.zip and city:
        # A footer may name the legal venue; use the postal address for city spelling.
        postal = re.compile(r"^(?:[A-Z]{1,3}-)?" + re.escape(issuer.address.zip) + r"\s+([^\d|;:]+)$")
        candidates = {m[1].strip() for line in second_text.splitlines() if (m := postal.fullmatch(line.strip()))}
        if not candidates and reading_text:
            # Native PDF text may join the address and a neighbouring column.
            # Accept the reading-order city's spelling only beside the same ZIP in both.
            for line in reading_text.splitlines():
                match = postal.fullmatch(line.strip())
                if match:
                    value = match[1].strip()
                    address_start = re.escape(issuer.address.zip) + r"[ \t]+" + re.escape(value)
                    if re.search(r"(?<!\w)" + address_start + r"(?!\w)", second_text, re.I):
                        candidates.add(value)
        if len(candidates) == 1:
            candidate = candidates.pop()
            # Independent address blocks can confirm even distant spellings (e.g. Genève/Geneva).
            address_lines = [line.strip() for line in reading_text.splitlines() if line.strip()]
            street = issuer.address.street
            corroborated = street and any(
                street.casefold() in previous.casefold()
                and (match := postal.fullmatch(current)) and match[1].strip() == candidate
                for previous, current in zip(address_lines, address_lines[1:])
            )
            if corroborated or SequenceMatcher(None, city.casefold(), candidate.casefold()).ratio() >= 0.75:
                city = candidate
    if issuer.address.street and house:
        street = re.escape(issuer.address.street)
        numbers = re.findall(r"^" + street + r"[, ]+([0-9]+[a-zA-Z]?)\s*$", second_text, re.M | re.I)
        if len(set(numbers)) == 1:
            house = numbers[0]
    address = issuer.address.model_copy(update={
        "street": printed_spelling(issuer.address.street, second_text),
        "city": printed_spelling(city, second_text),
        "house_number": house,
    })
    name = printed_spelling(issuer.name, second_text)
    if name and address.street and house and not ENDS_WITH_LEGAL_FORM.search(name):
        # Prefer a corroborated legal suffix in the issuer address block over a footer misread.
        block = re.search(r"^([^\n]+)\n" + re.escape(address.street) + r"[, ]+"
                          + re.escape(house) + r"[ \t]*$", second_text, re.M | re.I)
        if block:
            candidate = block[1].strip()
            glyphs = str.maketrans({"i": "l", "1": "l", "|": "l"})
            if (ENDS_WITH_LEGAL_FORM.search(candidate)
                    and candidate.casefold().translate(glyphs) == name.casefold().translate(glyphs)):
                name = candidate
    issuer = issuer.model_copy(update={"name": name, "address": address})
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
