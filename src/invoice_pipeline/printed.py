"""Turn amounts and dates, as an invoice prints them, into numbers and dates."""

import re
from datetime import date

import dateparser

NUMBER = re.compile(r"-?\d(?:[\d'’.,]|\s(?=\d{3}(?!\d)))*")
WHOLE_UNITS_DASH = re.compile(r"[.,]\s*[-\u2013\u2014]+")
DATE_LANGUAGES = ["de", "fr", "it", "en"]
COMPACT_DATE = re.compile(r"(\d{2})(\d{2})(\d{2}|\d{4})")
LEADING_WORDS = re.compile(r"^[^\d,:]+[,:]\s*")


def parse_amount(printed: str | None) -> float | None:
    """`1'234.50`, `1.234,50`, `1 234,50`, `CHF 845.–` -> 1234.5, 1234.5, 1234.5, 845.0."""
    if not printed:
        return None
    text = WHOLE_UNITS_DASH.sub("", printed)
    candidates = NUMBER.findall(text)
    if not candidates:
        return None
    number = max(candidates, key=len).strip(" .,'’")
    negative = number.startswith("-")
    digits_and_separators = number.lstrip("-")

    decimals = ""
    last_separator = max(digits_and_separators.rfind("."), digits_and_separators.rfind(","))
    if last_separator != -1:
        tail = digits_and_separators[last_separator + 1:]
        if len(tail) in (1, 2) and tail.isdigit():
            decimals = tail
            digits_and_separators = digits_and_separators[:last_separator]

    whole = re.sub(r"\D", "", digits_and_separators)
    if not whole:
        return None
    value = float(f"{whole}.{decimals or '0'}")
    return -value if negative else value


def parse_date(printed: str | None) -> date | None:
    """`15.12.2025`, `15. Dezember 2025`, `December 15, 2025`, `2025-12-15` -> 2025-12-15."""
    if not printed:
        return None
    compact = COMPACT_DATE.fullmatch(printed.strip())
    if compact:
        day, month, year = compact.groups()
        printed = f"{day}.{month}.{year}"
    parsed = dateparser.parse(
        printed, languages=DATE_LANGUAGES, settings={"DATE_ORDER": "DMY", "STRICT_PARSING": True, "PARSERS": ["absolute-time"]}
    )
    if parsed is None and LEADING_WORDS.match(printed):
        return parse_date(LEADING_WORDS.sub("", printed))
    return parsed.date() if parsed else None


def is_printed_amount(value: float, text: str) -> bool:
    """Whether the amount appears in the text in a usual Swiss, German or English form."""
    whole, cents = f"{abs(value):.2f}".split(".")
    grouped = f"{int(whole):,}"
    forms = {f"{whole}.{cents}", f"{whole},{cents}", f"{grouped}.{cents}", f"{grouped.replace(',', '.')},{cents}"}
    if cents == "00":
        forms |= {f"{base}{dash}" for base in (whole, grouped, grouped.replace(",", ".")) for dash in (".-", ".–", ".—", ",-", ",–", ",—")}
    haystack = squash(text)
    return any(squash(form) in haystack for form in forms)


def squash(text: str) -> str:
    return re.sub(r"[\s'’`]", "", text).upper()


def without_spaces(text: str) -> str:
    return re.sub(r"\s", "", text)


def compact(text: str | None) -> str:
    return without_spaces(text or "").upper()


def is_printed_code(code: str, text: str) -> bool:
    """The code appears in the text, ignoring spaces and case; tags and pipes go first, so a code split across table cells counts."""
    return compact(code) in compact(re.sub(r"<[^>]+>|\|", "", text))


def iban_checksum_ok(iban: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{8,30}", iban)) and mod97_ok(iban)


def reference_checksum_ok(reference: str) -> bool:
    """An RF creditor reference passes mod 97; a 27-digit QR reference passes the recursive mod 10."""
    if reference.startswith("RF"):
        return mod97_ok(reference)
    carry = 0
    for digit in reference:
        carry = (0, 9, 4, 6, 8, 2, 7, 1, 3, 5)[(carry + int(digit)) % 10]
    return carry == 0


def mod97_ok(value: str) -> bool:
    rotated = value[4:] + value[:4]
    return int("".join(str(int(char, 36)) for char in rotated)) % 97 == 1
