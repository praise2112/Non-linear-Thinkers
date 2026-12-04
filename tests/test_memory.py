"""Focused Memory Layer tests with synthetic SQLite data and mocked decisions."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date

import pytest

from invoice_pipeline.checks import Records
from invoice_pipeline.decision import MEMORY_ADVISORY, SYSTEM, decide
from invoice_pipeline.memory import MemoryProvider, MemoryUnavailableError
from utils.constants import Currency
from utils.models import InvoiceExtraction


IBAN_A = "CH9300762011623852957"
IBAN_B = "CH5604835012345678009"
UID_A = "CHE-123.456.789"
UID_B = "CHE-987.654.321"


@pytest.fixture
def memory_db(tmp_path):
    path = tmp_path / "memory.sqlite"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE vendors (
                vendor_key INTEGER PRIMARY KEY,
                uid TEXT NOT NULL UNIQUE,
                name TEXT,
                iban TEXT,
                street TEXT,
                house_number TEXT,
                zip TEXT,
                city TEXT,
                country TEXT
            );
            CREATE TABLE paid_invoices (
                vendor_key INTEGER NOT NULL REFERENCES vendors(vendor_key),
                invoice_number TEXT NOT NULL,
                issued_on TEXT NOT NULL,
                total REAL NOT NULL,
                currency TEXT NOT NULL,
                paid_on TEXT NOT NULL,
                PRIMARY KEY (vendor_key, invoice_number)
            );
            CREATE TABLE blacklist (
                name TEXT NOT NULL,
                uid TEXT NOT NULL,
                iban TEXT NOT NULL,
                reason TEXT NOT NULL
            );
            """,
        )
        connection.executemany(
            "INSERT INTO vendors VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (1, UID_A, "Müller Handel AG", IBAN_A, "Hauptstrasse", "5", "4051", "Basel", "CH"),
                (2, UID_B, "Other Supplier SA", IBAN_B, "Rue Centrale", "4", "1201", "Genève", "CH"),
            ],
        )
        connection.executemany(
            "INSERT INTO paid_invoices VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1, "INV-001", "2025-01-03", 100.0, "CHF", "2025-01-20"),
                (1, "INV-002", "2025-02-03", 200.0, "CHF", "2025-02-20"),
                (1, "INV-003", "2025-03-03", 80.0, "EUR", "2025-03-20"),
            ],
        )
        connection.execute(
            "INSERT INTO blacklist VALUES (?, ?, ?, ?)",
            ("Müller Handel AG", UID_A, IBAN_A, "Synthetic fixture reason"),
        )
    return path


def _extraction(
    *,
    uid: str | None = UID_A,
    name: str | None = "Müller Handel AG",
    iban: str | None = IBAN_A,
    currency: Currency | None = Currency.CHF,
    total: float | None = 100.0,
    number: str | None = "INV-001",
) -> InvoiceExtraction:
    return InvoiceExtraction(
        number=number,
        issued_on=date(2025, 4, 1),
        currency=currency,
        issuer={"uid": uid, "name": name},
        total=total,
        payment={"iban": iban},
    )


def test_exact_uid_has_highest_priority_and_conflicting_support_is_explicit(memory_db):
    context = MemoryProvider(memory_db).retrieve(
        _extraction(name="Other Supplier SA", iban=IBAN_B), "Invoice text"
    )

    assert context["vendor"]["status"] == "uid_match_with_supporting_conflict"
    candidates = context["vendor"]["candidates"]
    assert candidates[0]["identity_evidence"] == "exact_uid"
    assert candidates[0]["matched_by"] == ["uid"]
    assert candidates[1]["identity_evidence"] == "supporting_only"
    assert set(candidates[1]["matched_by"]) >= {"iban", "name"}
    assert candidates[0]["attribute_comparisons"]["name"] == "different"
    assert candidates[0]["attribute_comparisons"]["iban"] == "different"


def test_name_spelling_similarity_is_supporting_only(memory_db):
    context = MemoryProvider(memory_db).retrieve(
        _extraction(uid=None, name="Muller Handl", iban=None), "invoice"
    )
    candidate = context["vendor"]["candidates"][0]

    assert context["vendor"]["status"] == "supporting_match_only"
    assert candidate["identity_evidence"] == "supporting_only"
    assert candidate["name_similarity_score"] >= 0.82
    assert candidate["similarity_score_type"] == "string_similarity_not_probability"


def test_unknown_vendor_returns_no_match(memory_db):
    context = MemoryProvider(memory_db).retrieve(
        _extraction(uid="CHE-111.222.333", name="Unknown Company", iban=None), "invoice"
    )
    assert context["vendor"]["status"] == "no_match"
    assert context["vendor"]["candidates"] == []
    assert context["invoice_history"] is None


def test_duplicate_uid_records_are_reported_as_an_ambiguous_identity(tmp_path):
    path = tmp_path / "uid_collision.sqlite"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE vendors (
                vendor_key INTEGER PRIMARY KEY, uid TEXT, name TEXT, iban TEXT,
                street TEXT, house_number TEXT, zip TEXT, city TEXT, country TEXT
            );
            CREATE TABLE paid_invoices (
                vendor_key INTEGER, invoice_number TEXT, issued_on TEXT,
                total REAL, currency TEXT, paid_on TEXT
            );
            CREATE TABLE blacklist (name TEXT, uid TEXT, iban TEXT, reason TEXT);
            INSERT INTO vendors VALUES (1, 'CHE-123.456.789', 'First Vendor', NULL, NULL, NULL, NULL, NULL, 'CH');
            INSERT INTO vendors VALUES (2, 'CHE-123.456.789', 'Second Vendor', NULL, NULL, NULL, NULL, NULL, 'CH');
            """
        )

    context = MemoryProvider(path).retrieve(_extraction(name="First Vendor", iban=None), "invoice")
    assert context["vendor"]["status"] == "ambiguous_uid_match"
    assert len(context["vendor"]["candidates"]) == 2


@pytest.mark.parametrize(
    ("invoice_iban", "stored_iban", "expected"),
    [
        (IBAN_A, None, "database_value_missing"),
        (None, IBAN_A, "invoice_value_missing"),
        (None, None, "both_values_missing"),
    ],
)
def test_missing_iban_is_unknown_not_a_mismatch(memory_db, invoice_iban, stored_iban, expected):
    with sqlite3.connect(memory_db) as connection:
        connection.execute(
            "UPDATE vendors SET iban = ? WHERE vendor_key = 1", (stored_iban,)
        )
    context = MemoryProvider(memory_db).retrieve(
        _extraction(iban=invoice_iban), "invoice"
    )
    exact = context["vendor"]["candidates"][0]
    assert exact["attribute_comparisons"]["iban"] == expected
    assert all(item["kind"] != "vendor_iban_difference" for item in context["discrepancies"])


def test_history_and_discrepancies_are_evidence_only_and_never_replace_invoice_values(memory_db):
    extraction = _extraction(iban=IBAN_B, total=999.0, number="INV-002")
    original = extraction.model_dump(mode="json")
    context = MemoryProvider(memory_db).retrieve(extraction, "Total CHF 999.00")
    history = context["invoice_history"]

    assert history["paid_invoice_count"] == 3
    assert history["currency_counts_in_paid_history"] == {"CHF": 2, "EUR": 1}
    assert history["paid_invoice_sample"][0]["invoice_number"] == "INV-003"
    kinds = {item["kind"] for item in context["discrepancies"]}
    assert kinds >= {
        "vendor_iban_difference",
        "historical_invoice_number_match",
        "total_outside_history_range",
    }
    assert extraction.model_dump(mode="json") == original
    assert IBAN_A not in json.dumps(context)
    assert IBAN_B not in json.dumps(context)


def test_blacklist_evidence_is_separate_and_includes_match_attribute_and_reason(memory_db):
    context = MemoryProvider(memory_db).retrieve(_extraction(), "invoice")
    assert context["blacklist"]["review_required"] is True
    assert context["blacklist"]["source"] == "sqlite:blacklist"
    evidence = context["blacklist"]["matches"][0]
    assert set(evidence["matching_attributes"]) >= {"iban", "uid"}
    assert evidence["recorded_reason"] == "Synthetic fixture reason"
    assert "human review" in evidence["warning"]
    assert "fraud conclusion" in evidence["warning"]


def test_terminology_keeps_original_text_and_regional_hints_do_not_infer_language(memory_db):
    context = MemoryProvider(memory_db).retrieve(
        _extraction(), "Rechnungsdatum\nGesamtbetrag CHF 100.00"
    )
    terms = context["terminology_suggestions"]
    assert any(
        item["original_ocr_text"] == "Rechnungsdatum"
        and item["suggested_concept"] == "issued_on"
        for item in terms
    )
    assert context["regional_hints"]["country_source"] == "exact_uid_vendor_record"
    assert context["regional_hints"]["country_inferred_from_language"] is False


def test_empty_database_is_supported(memory_db):
    with sqlite3.connect(memory_db) as connection:
        connection.execute("DELETE FROM blacklist")
        connection.execute("DELETE FROM paid_invoices")
        connection.execute("DELETE FROM vendors")
    context = MemoryProvider(memory_db).retrieve(_extraction(), "invoice")
    assert context["vendor"]["status"] == "no_match"
    assert context["blacklist"]["review_required"] is False


def test_exact_vendor_with_sparse_history_and_empty_blacklist(memory_db):
    with sqlite3.connect(memory_db) as connection:
        connection.execute("DELETE FROM paid_invoices")
        connection.execute("DELETE FROM blacklist")
    context = MemoryProvider(memory_db).retrieve(_extraction(), "invoice")
    assert context["vendor"]["status"] == "exact_uid_match"
    assert context["invoice_history"]["paid_invoice_count"] == 0
    assert context["invoice_history"]["total_ranges_by_currency"] == {}
    assert context["blacklist"]["review_required"] is False


def test_malformed_ocr_text_returns_empty_text_hints(memory_db):
    context = MemoryProvider(memory_db).retrieve(_extraction(), None)
    assert context["terminology_suggestions"] == []
    assert context["regional_hints"]["currency_mentions_in_ocr"] == []
    assert any("OCR text was missing or malformed" in item for item in context["limitations"])


def test_unexpected_historical_value_fails_memory_open_without_changing_extraction(memory_db):
    with sqlite3.connect(memory_db) as connection:
        connection.execute("UPDATE paid_invoices SET total = 'not-a-number' WHERE vendor_key = 1")
    with pytest.raises(MemoryUnavailableError, match="no context was used"):
        MemoryProvider(memory_db).retrieve(_extraction(), "invoice")


def test_locked_database_is_reported_as_memory_unavailable(memory_db):
    lock = sqlite3.connect(memory_db, timeout=1)
    try:
        lock.execute("BEGIN EXCLUSIVE")
        lock.execute("UPDATE vendors SET city = city WHERE vendor_key = 1")
        with pytest.raises(MemoryUnavailableError, match="unavailable"):
            MemoryProvider(memory_db)
    finally:
        lock.rollback()
        lock.close()


def test_unavailable_memory_does_not_create_a_database_file(tmp_path):
    path = tmp_path / "missing.sqlite"
    with pytest.raises(MemoryUnavailableError, match="unavailable"):
        MemoryProvider(path)
    assert not path.exists()


def test_memory_and_existing_records_access_database_read_only(memory_db):
    original_hash = hashlib.sha256(memory_db.read_bytes()).hexdigest()
    MemoryProvider(memory_db).retrieve(_extraction(), "invoice")
    Records(memory_db)
    assert hashlib.sha256(memory_db.read_bytes()).hexdigest() == original_hash


class CapturingDecisionClient:
    def __init__(self):
        self.calls = []

    def json_answer(self, system, user, schema, max_tokens):
        self.calls.append((system, user, schema, max_tokens))
        return {"decision": "pay", "reason": "All existing controls passed."}


def test_memory_disabled_preserves_existing_decision_prompt():
    client = CapturingDecisionClient()
    decide(client, _extraction(), [])
    system, user, _schema, _max_tokens = client.calls[0]
    assert system == SYSTEM
    assert "Historical/vendor context" not in user


def test_memory_context_is_separate_and_explicitly_advisory():
    client = CapturingDecisionClient()
    context = {"discrepancies": [{"kind": "total_outside_history_range"}]}
    decision = decide(client, _extraction(), [], memory_context=context)
    system, user, _schema, _max_tokens = client.calls[0]

    assert decision.decision == "pay"
    assert system == SYSTEM + MEMORY_ADVISORY
    assert "not a control result" in system
    assert json.dumps(context, sort_keys=True) in user
    assert "Fields read from the invoice:" in user
