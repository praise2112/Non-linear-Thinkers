"""Read-only vendor and invoice-history context for the existing decision pipeline."""

from __future__ import annotations

import copy
import re
import sqlite3
import threading
import unicodedata
from collections import Counter
from contextlib import contextmanager
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterator


_VENDOR_COLUMNS = (
    "vendor_key, uid, name, iban, street, house_number, zip, city, country"
)
_UID_SQL = (
    "upper(replace(replace(replace(replace(replace(uid,' ',''),'-',''),'.',''),'/',''),':','')) = ?"
)
_IBAN_SQL = "upper(replace(replace(replace(iban,' ',''),'-',''),'.','')) = ?"
_LEXICON = {
    "number": ("Rechnungsnummer", "Rechnung Nr", "Numéro de facture", "Numero fattura", "Invoice number"),
    "issued_on": ("Rechnungsdatum", "Date de facture", "Data fattura", "Invoice date"),
    "due_on": ("Zahlbar bis", "Fälligkeitsdatum", "Date d’échéance", "Scadenza", "Due date"),
    "subtotal": ("Zwischensumme", "Total HT", "Imponibile", "Net amount", "Subtotal"),
    "total": ("Gesamtbetrag", "Total à payer", "Importo totale", "Amount due", "Grand total"),
    "issuer": ("Rechnungssteller", "Fournisseur", "Fornitore", "Supplier", "Issuer"),
    "payment.iban": ("IBAN", "Bankkonto", "Compte bancaire", "Conto bancario", "Bank account"),
    "payment.reference": ("Zahlungsreferenz", "Référence de paiement", "Riferimento", "Payment reference"),
}
_STOPWORDS = {"ag", "sa", "sarl", "gmbh", "ltd", "inc", "srl", "spa", "sàrl"}


class MemoryUnavailableError(RuntimeError):
    """Raised when the optional memory database cannot safely serve context."""


def _compact(value: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def _normalize_name(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKD", (value or "").casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    words = re.findall(r"[a-z0-9]+", normalized)
    words = [word for word in words if word not in _STOPWORDS]
    return " ".join(words)


def _currency(extraction: Any) -> str | None:
    value = getattr(extraction, "currency", None)
    return getattr(value, "value", value)


class MemoryProvider:
    """Build compact context from the actual Elsinore schema without writing to SQLite.

    UID matches are the only identity confirmation. Names (including spelling similarity)
    and IBAN matches are supporting evidence. Full IBAN values are never returned.
    """

    def __init__(self, database_path: str | Path) -> None:
        path = Path(database_path)
        if not path.is_file():
            raise MemoryUnavailableError("Memory database file is unavailable.")
        self.database_path = path
        self._uri = f"{path.resolve().as_uri()}?mode=ro"
        self._cache: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        self._cache_lock = threading.Lock()
        try:
            with self._connect() as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                if not {"vendors", "paid_invoices", "blacklist"}.issubset(tables):
                    raise MemoryUnavailableError("Memory database schema is unsupported.")
                for table, expected in (
                    ("vendors", {"vendor_key", "uid", "name", "iban", "street", "house_number", "zip", "city", "country"}),
                    ("paid_invoices", {"vendor_key", "invoice_number", "issued_on", "total", "currency", "paid_on"}),
                    ("blacklist", {"name", "uid", "iban", "reason"}),
                ):
                    columns = {
                        row[1] for row in connection.execute(f"PRAGMA table_info({table})")
                    }
                    if not expected.issubset(columns):
                        raise MemoryUnavailableError("Memory database schema is unsupported.")
        except sqlite3.Error as error:
            raise MemoryUnavailableError("Memory database is unavailable.") from error

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._uri, uri=True, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        try:
            yield connection
        finally:
            connection.close()

    def retrieve(self, extraction: Any, invoice_text: str) -> dict[str, Any]:
        """Return source-tagged advisory evidence; never alter the extraction."""
        issuer = getattr(extraction, "issuer", None)
        payment = getattr(extraction, "payment", None)
        uid = getattr(issuer, "uid", None)
        name = getattr(issuer, "name", None)
        iban = getattr(payment, "iban", None)
        currency = _currency(extraction)
        safe_text = invoice_text if isinstance(invoice_text, str) else ""
        try:
            candidates = self._vendor_candidates(uid, name, iban)
            exact = next(
                (item for item in candidates if item["identity_evidence"] == "exact_uid"),
                None,
            )
            if exact:
                historical = self._history(exact["vendor_key"])
            else:
                historical = None
            blacklist = self._blacklist(uid, name, iban)
            discrepancies = self._discrepancies(extraction, exact, historical)
            regional = self._regional_hints(safe_text, exact, currency)
            terminology = self._terminology(safe_text)
        except (sqlite3.Error, TypeError, ValueError, AttributeError, KeyError) as error:
            raise MemoryUnavailableError("Memory lookup failed; no context was used.") from error

        status = self._vendor_status(candidates)
        limitations = [
            "The database has no vendor alias, payment-method, or payment-reference fields.",
            "History includes paid invoices only and is comparison evidence, not a replacement.",
        ]
        if not isinstance(invoice_text, str):
            limitations.append("OCR text was missing or malformed; text-derived hints are empty.")
        return {
            "status": "available",
            "vendor": {
                "status": status,
                "candidates": [
                    {key: value for key, value in candidate.items() if key != "vendor_key"}
                    for candidate in candidates[:5]
                ],
                "identity_policy": (
                    "Only exact normalized UID is identity evidence; name and IBAN matches "
                    "are supporting evidence."
                ),
            },
            "invoice_history": historical,
            "terminology_suggestions": terminology,
            "regional_hints": regional,
            "discrepancies": discrepancies,
            "blacklist": blacklist,
            "limitations": limitations,
        }

    def _vendor_candidates(
        self, uid: str | None, name: str | None, iban: str | None
    ) -> list[dict[str, Any]]:
        uid_key, name_key, iban_key = _compact(uid), _normalize_name(name), _compact(iban)
        cache_key = (uid_key, name_key, iban_key)
        with self._cache_lock:
            cached = self._cache.get(cache_key)
        if cached is not None:
            return copy.deepcopy(cached)

        candidates: dict[int, dict[str, Any]] = {}
        try:
            with self._connect() as connection:
                if uid_key:
                    rows = connection.execute(
                        f"SELECT {_VENDOR_COLUMNS} FROM vendors WHERE {_UID_SQL}", (uid_key,)
                    ).fetchall()
                    for row in rows:
                        candidates[int(row["vendor_key"])] = self._candidate(
                            row, "uid", uid_key, name_key, iban_key, exact_uid=True
                        )
                if iban_key:
                    rows = connection.execute(
                        f"SELECT {_VENDOR_COLUMNS} FROM vendors WHERE {_IBAN_SQL}", (iban_key,)
                    ).fetchall()
                    for row in rows:
                        self._add_supporting(candidates, row, "iban", uid_key, name_key, iban_key)

                if name_key:
                    best: list[tuple[float, sqlite3.Row]] = []
                    for row in connection.execute(f"SELECT {_VENDOR_COLUMNS} FROM vendors"):
                        candidate_name = _normalize_name(row["name"])
                        if not candidate_name:
                            continue
                        score = SequenceMatcher(None, name_key, candidate_name).ratio()
                        if score >= 0.82:
                            best.append((score, row))
                            best.sort(key=lambda match: match[0], reverse=True)
                            del best[5:]
                    for score, row in best[:5]:
                        self._add_supporting(
                            candidates, row, "name", uid_key, name_key, iban_key, score=score
                        )
        except sqlite3.Error:
            raise

        results = list(candidates.values())
        results.sort(
            key=lambda candidate: (
                candidate["identity_evidence"] != "exact_uid",
                -len(candidate["matched_by"]),
                -(candidate.get("name_similarity_score") or 0),
            )
        )
        with self._cache_lock:
            self._cache[cache_key] = copy.deepcopy(results)
            if len(self._cache) > 512:
                self._cache.pop(next(iter(self._cache)))
        return results

    @staticmethod
    def _candidate(
        row: sqlite3.Row,
        match_type: str,
        uid: str,
        name: str,
        iban: str,
        *,
        exact_uid: bool = False,
        score: float | None = None,
    ) -> dict[str, Any]:
        profile = {
            key: row[key]
            for key in ("uid", "name", "street", "house_number", "zip", "city", "country")
        }
        return {
            "vendor_key": int(row["vendor_key"]),
            "identity_evidence": "exact_uid" if exact_uid else "supporting_only",
            "matched_by": [match_type],
            "profile": profile,
            "attribute_comparisons": {
                "uid": _comparison(uid, row["uid"], _compact),
                "name": _comparison(name, row["name"], _normalize_name),
                "iban": _comparison(iban, row["iban"], _compact),
            },
            "name_similarity_score": round(score, 4) if score is not None else None,
            "similarity_score_type": "string_similarity_not_probability" if score is not None else None,
        }

    def _add_supporting(
        self,
        candidates: dict[int, dict[str, Any]],
        row: sqlite3.Row,
        match_type: str,
        uid: str,
        name: str,
        iban: str,
        *,
        score: float | None = None,
    ) -> None:
        key = int(row["vendor_key"])
        if key not in candidates:
            candidates[key] = self._candidate(
                row, match_type, uid, name, iban, score=score
            )
            return
        candidate = candidates[key]
        if match_type not in candidate["matched_by"]:
            candidate["matched_by"].append(match_type)
            candidate["matched_by"].sort()
        if score is not None and (
            candidate["name_similarity_score"] is None
            or score > candidate["name_similarity_score"]
        ):
            candidate["name_similarity_score"] = round(score, 4)
            candidate["similarity_score_type"] = "string_similarity_not_probability"

    def _history(self, vendor_key: int) -> dict[str, Any]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT invoice_number, issued_on, total, currency, paid_on "
                "FROM paid_invoices WHERE vendor_key = ? ORDER BY issued_on DESC LIMIT 5",
                (vendor_key,),
            ).fetchall()
            aggregates = connection.execute(
                "SELECT currency, COUNT(*) AS invoice_count, MIN(total) AS minimum_total, "
                "MAX(total) AS maximum_total FROM paid_invoices "
                "WHERE vendor_key = ? GROUP BY currency",
                (vendor_key,),
            ).fetchall()
        invoices = [
            {
                "invoice_number": row["invoice_number"],
                "issued_on": row["issued_on"],
                "total": float(row["total"]),
                "currency": row["currency"],
                "paid_on": row["paid_on"],
            }
            for row in rows[:5]
        ]
        return {
            "paid_invoice_count": sum(int(row["invoice_count"]) for row in aggregates),
            "paid_invoice_sample": invoices,
            "currency_counts_in_paid_history": {
                str(row["currency"]): int(row["invoice_count"]) for row in aggregates
            },
            "total_ranges_by_currency": {
                str(row["currency"]): {
                    "minimum": float(row["minimum_total"]),
                    "maximum": float(row["maximum_total"]),
                }
                for row in aggregates
            },
            "source": "sqlite:paid_invoices; historical comparison only",
        }

    def _blacklist(
        self, uid: str | None, name: str | None, iban: str | None
    ) -> dict[str, Any]:
        uid_key, name_key, iban_key = _compact(uid), _normalize_name(name), _compact(iban)
        matches: dict[tuple[str, str], set[str]] = {}
        with self._connect() as connection:
            rows = []
            if uid_key:
                rows.extend(
                    (row, "uid")
                    for row in connection.execute(
                        f"SELECT name, uid, iban, reason FROM blacklist WHERE {_UID_SQL}",
                        (uid_key,),
                    )
                )
            if iban_key:
                rows.extend(
                    (row, "iban")
                    for row in connection.execute(
                        f"SELECT name, uid, iban, reason FROM blacklist WHERE {_IBAN_SQL}",
                        (iban_key,),
                    )
                )
            if name_key:
                for row in connection.execute(
                    "SELECT name, uid, iban, reason FROM blacklist WHERE name IS NOT NULL"
                ):
                    if _normalize_name(row["name"]) == name_key:
                        rows.append((row, "name"))
            for row, attribute in rows:
                key = (str(row["reason"]), str(row["name"]))
                matches.setdefault(key, set()).add(attribute)
        evidence = [
            {
                "matching_attributes": sorted(attributes),
                "recorded_reason": reason,
                "warning": "Potential blacklist match requires human review; it is not a fraud conclusion.",
            }
            for (reason, _name), attributes in matches.items()
        ]
        return {
            "matches": evidence,
            "review_required": bool(evidence),
            "source": "sqlite:blacklist",
        }

    @staticmethod
    def _vendor_status(candidates: list[dict[str, Any]]) -> str:
        exact = [item for item in candidates if item["identity_evidence"] == "exact_uid"]
        if len(exact) > 1:
            return "ambiguous_uid_match"
        if exact:
            return "uid_match_with_supporting_conflict" if len(candidates) > 1 else "exact_uid_match"
        if len(candidates) == 1:
            return "supporting_match_only"
        if candidates:
            return "ambiguous_supporting_matches"
        return "no_match"

    @staticmethod
    def _discrepancies(
        extraction: Any,
        exact: dict[str, Any] | None,
        history: dict[str, Any] | None,
    ) -> list[dict[str, str]]:
        if exact is None:
            return []
        discrepancies = []
        comparison = exact["attribute_comparisons"]
        if comparison["iban"] == "different":
            discrepancies.append({
                "field": "payment.iban",
                "kind": "vendor_iban_difference",
                "message": "Printed invoice IBAN differs from the exact-UID vendor record; review manually.",
            })
        if history:
            invoice_number = getattr(extraction, "number", None)
            if invoice_number and any(
                _compact(invoice_number) == _compact(row["invoice_number"])
                for row in history["paid_invoice_sample"]
            ):
                discrepancies.append({
                    "field": "number",
                    "kind": "historical_invoice_number_match",
                    "message": "Invoice number appears in recent paid history; existing checks remain authoritative.",
                })
            current_currency = _currency(extraction)
            ranges = history["total_ranges_by_currency"]
            if current_currency and ranges and current_currency not in ranges:
                discrepancies.append({
                    "field": "currency",
                    "kind": "currency_not_seen_in_history",
                    "message": "Printed invoice currency is absent from paid history.",
                })
            current_total = getattr(extraction, "total", None)
            total_range = ranges.get(current_currency) if current_currency else None
            if current_total is not None and total_range and not (
                total_range["minimum"] <= current_total <= total_range["maximum"]
            ):
                discrepancies.append({
                    "field": "total",
                    "kind": "total_outside_history_range",
                    "message": "Printed invoice total is outside the recent paid-history range.",
                })
        return discrepancies

    @staticmethod
    def _regional_hints(
        invoice_text: str,
        exact: dict[str, Any] | None,
        currency: str | None,
    ) -> dict[str, Any]:
        vendor_country = exact["profile"].get("country") if exact else None
        currencies = sorted(set(re.findall(r"(?<![A-Z])(?:CHF|EUR)(?![A-Z])", invoice_text.upper())))
        if "€" in invoice_text and "EUR" not in currencies:
            currencies.append("EUR")
        return {
            "vendor_country": vendor_country,
            "country_source": "exact_uid_vendor_record" if vendor_country else "unknown",
            "country_inferred_from_language": False,
            "currency_printed_in_invoice": currency,
            "currency_mentions_in_ocr": currencies,
            "date_guidance": "Day-first and ISO dates may occur; preserve printed evidence if ambiguous.",
            "amount_guidance": "Separators vary; never resolve an ambiguous amount from regional expectations.",
        }

    @staticmethod
    def _terminology(invoice_text: str) -> list[dict[str, Any]]:
        suggestions = []
        lines = [line.strip() for line in invoice_text.splitlines() if line.strip()]
        for line in lines:
            normalized = _normalize_name(line)
            for concept, terms in _LEXICON.items():
                best_term, best_score = None, 0.0
                for term in terms:
                    candidate = _normalize_name(term)
                    if candidate and candidate in normalized:
                        best_term, best_score = term, 1.0
                        break
                    score = SequenceMatcher(None, candidate, normalized).ratio()
                    if score > best_score:
                        best_term, best_score = term, score
                if best_term and best_score >= 0.82:
                    suggestions.append({
                        "original_ocr_text": line,
                        "suggested_concept": concept,
                        "matched_dictionary_term": best_term,
                        "similarity_score": round(best_score, 4),
                        "score_type": "string_similarity_not_probability",
                    })
        return suggestions[:12]


def _comparison(
    invoice_value: str,
    database_value: str | None,
    normalize: Any,
) -> str:
    invoice_key = normalize(invoice_value or "")
    database_key = normalize(database_value or "")
    if not invoice_key and not database_key:
        return "both_values_missing"
    if not invoice_key:
        return "invoice_value_missing"
    if not database_key:
        return "database_value_missing"
    return "match" if database_key == invoice_key else "different"
