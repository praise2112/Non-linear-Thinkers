import sqlite3

import pytest

from invoice_pipeline.demo import RECORD_RULES, ObservedTeammateClient, parse_pipeline
from qr_pipeline.checks import Records
from qr_pipeline.llm import IDENTITY
from qr_pipeline.pipeline import process_invoice

UID = "CHE-626.912.325"
IBAN = "CH5604835012345678009"
FIELDS = {"issuer_uid": UID, "issuer_name": "Example AG", "iban": IBAN, "number": "INV-1",
          "issued_on": "01.01.2025", "due_on": "31.01.2025", "currency": "CHF",
          "subtotal": "100.00", "total": "108.10",
          "vat_lines": [{"rate": "8.1", "base": "100.00", "amount": "8.10"}]}
TEXT = f"{UID}\nExample AG\nInvoice INV-1\n{IBAN}\nNet 100.00\nVAT 8.1% 8.10\nGross 108.10"


class Reader:
    def __init__(self, answer: dict):
        self.answer = answer

    def json_answer(self, system, user, schema, max_tokens):
        return self.answer


def records_with_vendor_iban(path, iban: str) -> Records:
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE vendors(vendor_key, uid, iban);
            CREATE TABLE blacklist(uid, iban, name, reason);
            CREATE TABLE paid_invoices(vendor_key, invoice_number);
        """)
        db.execute("INSERT INTO vendors VALUES (1, ?, ?)", (UID, iban))
    return Records(path)


def test_the_teammate_pipeline_reports_its_stages_and_pays_a_clean_invoice(tmp_path):
    stages = []
    result = process_invoice(Reader(FIELDS), TEXT, TEXT, records_with_vendor_iban(tmp_path / "r.db", IBAN),
                             report=lambda stage, value: stages.append(stage))
    assert stages == ["fields_read", "checks", "decision"]
    assert result["decision"] == "pay"


def test_with_records_off_the_teammate_pipeline_pays_an_iban_the_vendor_record_rejects(tmp_path):
    records = records_with_vendor_iban(tmp_path / "r.db", "CH9300762011623852957")
    held = process_invoice(Reader(FIELDS), TEXT, TEXT, records)
    paid = process_invoice(Reader(FIELDS), TEXT, TEXT, records, rules_off=RECORD_RULES)
    assert (held["decision"], held["reason_codes"]) == ("not_pay", ["iban_mismatch"])
    assert paid["decision"] == "pay"


def test_a_pipeline_outside_the_allowlist_or_a_switch_his_pipeline_lacks_is_refused():
    assert parse_pipeline(None, frozenset()) == "ours"
    assert parse_pipeline("aditya", frozenset({"qr", "records"})) == "aditya"
    with pytest.raises(ValueError, match="unknown pipeline"):
        parse_pipeline("other", frozenset())
    with pytest.raises(ValueError, match="totals"):
        parse_pipeline("aditya", frozenset({"totals"}))


def test_with_reasks_off_the_teammate_reread_is_answered_without_apertus(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LLM_API_KEY", "unused")
    calls = []
    reader = ObservedTeammateClient(tmp_path, calls.append, frozenset({"reasks"}))
    answer = reader.json_answer(IDENTITY + "Copy only the requested fields from the two OCR transcripts.", "text",
                                {"type": "object", "properties": {}, "required": []}, max_tokens=50)
    assert (answer, calls, reader.gateway_calls) == ({}, [], 0)
