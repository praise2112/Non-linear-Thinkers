"""Restore the printed spelling of the issuer's name and address from a second OCR's text.

LightOnOCR can autocorrect a printed typo ("Versoxi" to "Versoix"); PP-OCR copies what it sees.
"""

import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher

from utils.models import InvoiceExtraction

from .extraction import ENDS_WITH_LEGAL_FORM

MIN_SIMILARITY = 0.85
LOOKALIKES = str.maketrans("I1|0’`", "lllo''")
LOOKALIKE_LETTERS = set("liI1|t!")  # thin letters OCR swaps for each other


def with_printed_spelling(extraction: InvoiceExtraction, second_text: str, invoice_text: str) -> InvoiceExtraction:
    issuer = extraction.issuer
    street = printed_spelling(issuer.address.street, second_text)
    zip_code = issuer.address.zip
    address = issuer.address.model_copy(update={
        "street": street,
        "house_number": voted_house_number({issuer.address.street, street}, issuer.address.house_number, zip_code,
                                           (invoice_text, second_text)),
        "city": city_after_zip(zip_code, printed_spelling(issuer.address.city, second_text), second_text),
    })
    name = with_legal_form_reading(printed_spelling(issuer.name, second_text), (invoice_text, second_text))
    issuer = issuer.model_copy(update={"name": name, "address": address})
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


def with_legal_form_reading(name: str | None, texts: tuple[str, ...]) -> str | None:
    """The name as a text prints it with a legal form, when ours differs from that by one look-alike letter (Sàri, Sàrl)."""
    if not name or " " not in name or ENDS_WITH_LEGAL_FORM.search(name):
        return name
    prefix, last = name.rsplit(" ", 1)
    for text in texts:
        for word in re.findall(re.escape(prefix) + r"[ \t]+([^\s,;]+)", text):
            differing = [pair for pair in zip(last, word) if pair[0] != pair[1]]
            if len(word) == len(last) and len(differing) == 1 and set(differing[0]) <= LOOKALIKE_LETTERS and ENDS_WITH_LEGAL_FORM.search(word):
                return f"{prefix} {word}"
    return name


def city_after_zip(zip_code: str | None, city: str | None, second_text: str) -> str | None:
    """The city most often printed right after the zip, when it differs from city by a typo only."""
    if not zip_code or not city:
        return city
    size = len(city.split())
    after_zip = re.findall(r"(?<![\d.])" + re.escape(zip_code) + r"[ \t]+([^\n·|]+)", second_text)
    runs = Counter(" ".join(run.split()[:size]).strip(".,;:·") for run in after_zip)
    if not runs:
        return city
    printed = runs.most_common(1)[0][0]
    typo = SequenceMatcher(None, city.lower(), printed.lower()).ratio() >= 0.75
    return printed if typo and not same_glyphs(printed, city) and not any(char.isdigit() for char in printed) else city


def voted_house_number(streets: set[str | None], number: str | None, zip_code: str | None, texts: tuple[str, ...]) -> str | None:
    """The number printed most often next to any spelling of the street across the OCR texts; a tie keeps number.
    A number that is not a plain one (12-14, 7/2) is kept as read."""
    street = "|".join(re.escape(spelling) for spelling in streets if spelling)
    if not street or not number or not re.fullmatch(r"\d+[a-zA-Z]?", number):
        return number
    after = re.compile(rf"(?:{street}),?[ \t]+(\d+[a-zA-Z]?)(?![\w/-])")
    before = re.compile(rf"(?<![\w./-])(\d+[a-zA-Z]?),?[ \t]+(?:{street})")
    votes = Counter()
    for text in texts:
        votes.update(match for match in after.findall(text) + before.findall(text) if match != zip_code)
    ranked = votes.most_common(2)
    if not ranked or (len(ranked) == 2 and ranked[0][1] == ranked[1][1]):
        return number
    return ranked[0][0]


def same_glyphs(first: str, second: str) -> bool:
    """Equal up to case, accents, spacing, punctuation or glyphs OCR confuses (l and I, rn and m), so a misread never wins."""
    return letters(first).lower() == letters(second).lower() or folded(first) == folded(second)


def folded(text: str) -> str:
    return letters(text.translate(LOOKALIKES)).lower().replace("rn", "m")


def letters(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if char.isalnum())
