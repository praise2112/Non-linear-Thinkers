import csv
import json
import sqlite3
import sys

import pytest

from invoice_pipeline import __main__ as cli
from invoice_pipeline.checks import Records, reference_ok
from invoice_pipeline.llm import ApertusAnswerError
from invoice_pipeline.pipeline import process_invoice

UID = "CHE-626.912.325"
IBAN = "CH5604835012345678009"
FIELDS = {"issuer_uid": UID, "issuer_name": "Example AG", "iban": IBAN, "number": "INV-1",
          "issued_on": "01.01.2025", "due_on": "31.01.2025", "currency": "CHF",
          "subtotal": "100.00", "total": "108.10",
          "vat_lines": [{"rate": "8.1", "base": "100.00", "amount": "8.10"}]}
TEXT = f"{UID}\nExample AG\nInvoice INV-1\n{IBAN}\nNet 100.00\nVAT 8.1% 8.10\nGross 108.10"


class Reader:
    model = "fixture"
    gateway_calls = tokens = 0

    def __init__(self, *answers):
        self.answers = iter(answers)
        self.schemas = []

    def json_answer(self, system, user, schema, max_tokens):
        self.schemas.append(schema["required"])
        answer = next(self.answers)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def records(tmp_path):
    path = tmp_path / "records.db"
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE vendors(vendor_key, uid, iban);
            CREATE TABLE blacklist(uid, iban, name, reason);
            CREATE TABLE paid_invoices(vendor_key, invoice_number);
        """)
        db.execute("INSERT INTO vendors VALUES (1, ?, ?)", (UID, IBAN))
    return Records(path)


@pytest.mark.parametrize(("value", "valid"), [
    ("210000000003139471430009017", True), ("210000000003139471430009018", False),
    ("RF18539007547034", True), ("RF19539007547034", False), ("RF1", False),
])
def test_reference_checks(value, valid):
    assert reference_ok(value) == valid


def test_one_targeted_reread_rechecks_every_control(records):
    bad_iban = IBAN[:-1] + "0"
    lighton = TEXT.replace(IBAN, bad_iban).replace("108.10", "109.10")
    reader = Reader({**FIELDS, "iban": bad_iban, "total": "109.10"}, {"iban": IBAN, "total": "108.10"})
    records.paid.add((1, "INV-1"))
    result = process_invoice(reader, lighton, TEXT, records)
    assert reader.schemas[1:] == [["iban", "total"]]
    assert result["extraction"].total == 108.10
    assert result["extraction"].payment.iban == IBAN
    assert result["reason_codes"] == ["already_paid"]
    assert result["decision"] == "not_pay"


def test_confirmed_printed_failures_are_logged_together(records):
    bad_uid = UID[:-1] + "9"
    bad_iban = IBAN[:-1] + "0"
    fields = {**FIELDS, "issuer_uid": bad_uid, "iban": bad_iban, "reference": "RF123",
              "currency": None, "due_on": "01.01.2024", "total": "109.10"}
    text = f"{bad_uid}\n{bad_iban}\nRF123\n109.10\n100.00\n8.1% 8.10"
    records.blacklist_by["name"]["example ag"] = {"name": "Example AG", "reason": "blocked"}
    result = process_invoice(Reader(fields), text, text, records)
    assert set(result["reason_codes"]) == {"uid_checksum", "uid_unknown", "missing_field",
        "blacklisted", "iban_checksum", "reference_checksum", "date_order", "sums_wrong"}


@pytest.mark.parametrize("patch", [{"reference": None}, {"reference": "RF18539007547034"},
                                   ApertusAnswerError("invalid JSON")])
def test_failed_reread_keeps_original_evidence(records, patch):
    result = process_invoice(Reader({**FIELDS, "reference": "RF123"}, patch), TEXT + "\nRF123", TEXT, records)
    assert result["extraction"].payment.reference == "RF123"
    assert result["needs_review"]
    assert result["review_reasons"][0]["field"] == "reference"
    assert "reference_checksum" in result["reason_codes"]
    assert result["decision"] == "not_pay"


def test_cli_writes_matching_outputs(tmp_path, records, monkeypatch):
    text_dir = tmp_path / "ocr"
    text_dir.mkdir()
    (text_dir / "one.txt").write_text(TEXT)
    out = tmp_path / "submission.csv"
    monkeypatch.setattr(sys, "argv", ["predict", "--text-dir", str(text_dir), "--second-text-dir",
                                     str(text_dir), "--out", str(out)])
    monkeypatch.setattr(cli, "Records", lambda path: records)
    monkeypatch.setattr(cli, "dotenv_values", dict)
    monkeypatch.setenv("LLM_NAME", "fixture")
    monkeypatch.setattr(cli, "ApertusClient", lambda model, cache: Reader(FIELDS))
    cli.main()
    with out.open() as stream:
        row, = csv.DictReader(stream)
    audit = json.loads(out.with_suffix(".reasons.jsonl").read_text())
    assert row["disposition"] == audit["decision"] == "pay"
    assert json.loads(row["extraction"]) == audit["extraction"]
    assert audit["needs_review"] is False
    assert audit["review_reasons"] == []
    assert audit["reason_codes"] == []
    assert audit["vat_lines"][0]["amount"] == 8.1


def test_exact_tolerance_and_missing_vat_amount(records):
    for total, codes in (("108.16", []), ("108.17", ["sums_wrong"])):
        text = TEXT.replace("108.10", total)
        result = process_invoice(Reader({**FIELDS, "total": total}), text, text, records)
        assert result["reason_codes"] == codes
    fields = {**FIELDS, "vat_lines": [{"rate": "8.1", "base": "100", "amount": None}]}
    assert process_invoice(Reader(fields), TEXT, TEXT, records)["decision"] == "not_pay"


def test_spelling_reconciliation_precedes_duplicate_check(records):
    records.paid.add((1, "INV-2025-108"))
    lighton = TEXT.replace("INV-1", "INV-2025-103")
    spelling = TEXT.replace("INV-1", "INV-2025-108")
    result = process_invoice(Reader({**FIELDS, "number": "INV-2025-103"}), lighton, spelling, records)
    assert result["extraction"].number == "INV-2025-108"
    assert result["reason_codes"] == ["already_paid"]


@pytest.mark.parametrize(("net_row", "expected_subtotal", "decision"), [
    ("Net total 150.00", 150, "pay"),
    ("<tr><td>Imponibile</td><td>150,00 CHF</td></tr>", 150, "pay"),
    ("Net total 149.00", 100, "not_pay"),
    ("Net total 150.00\nNet total 100.00", 100, "not_pay"),
    ("Order total 150.00", 100, "not_pay"),
])
def test_multiple_vat_bases_need_printed_subtotal(records, net_row, expected_subtotal, decision):
    fields = {**FIELDS, "total": "158.10", "vat_lines": [
        *FIELDS["vat_lines"], {"base": "50.00", "rate": "0", "amount": "0.00"},
    ]}
    text = f"{TEXT}\n50.00 at 0%: 0.00\n{net_row}\nTotal 158.10"
    result = process_invoice(Reader(fields), text, text, records)
    assert result["extraction"].subtotal == expected_subtotal
    assert result["decision"] == decision


@pytest.mark.parametrize(("second", "expected"), [
    (TEXT, UID),
    (TEXT + "\nCHE-123.456.789", None),
    (TEXT.replace(UID, "CHE-030.006.295"), None),
])
def test_missing_uid_requires_agreement_between_transcripts(records, second, expected):
    result = process_invoice(Reader({**FIELDS, "issuer_uid": None}), TEXT, second, records)
    assert result["extraction"].issuer.uid == expected


@pytest.mark.parametrize("other_field", ["VAT Invoice 00038", "Fattura 2025-0059", IBAN])
def test_invoice_memo_and_iban_are_not_payment_references(records, other_field):
    result = process_invoice(Reader({**FIELDS, "reference": other_field}), TEXT, TEXT, records)
    assert result["extraction"].payment.reference is None


def test_invoice_identifiers_require_printed_evidence(records):
    fields = {**FIELDS, "number": "Lieferung Nr. 4532", "iban": "CH0200000000000000000"}
    result = process_invoice(Reader(fields), TEXT + "\nLieferung Nr. 4532", TEXT, records)
    assert result["extraction"].number is None
    assert result["extraction"].payment.iban is None
    assert result["decision"] == "not_pay"


def test_reconcile_address_context_and_currency(records):
    fields = {**FIELDS, "issuer_city": "Zürich", "issuer_zip": "8001",
              "issuer_street": "Seestrasse", "issuer_house_number": "18", "currency": None}
    text = TEXT + "\nTotal 108.10 €\nSeestrasse 16\n8001 Zürch\nGerichtsstand Zürich"
    result = process_invoice(Reader(fields), text, text, records)
    assert result["extraction"].issuer.address.city == "Zürch"
    assert result["extraction"].issuer.address.house_number == "16"
    assert result["extraction"].currency == "EUR"


@pytest.mark.parametrize(("gross_row", "expected"), [("", None), ("\nAmount due 100.00", 100)])
def test_net_value_cannot_supply_an_absent_gross_total(records, gross_row, expected):
    fields = {**FIELDS, "total": "100.00"}
    text = f"{UID}\n{IBAN}\nInvoice INV-1\nNET TOTAL\n100.00\nVAT AT 8.1% ON 100.00\n8.10{gross_row}"
    result = process_invoice(Reader(fields), text, text, records)
    assert result["extraction"].total == expected
    assert result["decision"] == "not_pay"


def test_amount_digits_without_printed_rf_prefix_do_not_trigger_hold(records):
    text = TEXT + "\nBalance 108.10"
    result = process_invoice(Reader({**FIELDS, "reference": "RF 10810"}), text, text, records)
    assert result["extraction"].payment.reference is None
    assert result["decision"] == "pay"


def test_qr_overrides_before_checks_and_locks_fields(records):
    reader = Reader(FIELDS)
    qr = {"fields": {"iban": IBAN[:-1] + "0", "reference": None, "total": 108.10}, "errors": []}
    result = process_invoice(reader, TEXT, TEXT, records, qr=qr, spelling_pages=["pdf_text"])
    assert result["decision"] == "not_pay"
    assert set(result["reason_codes"]) == {"iban_checksum", "iban_mismatch", "qr_printed_mismatch"}
    assert result["reread_fields"] == []
    assert result["extraction"].payment.iban == qr["fields"]["iban"]
    assert result["provenance"]["printed_before_qr"]["iban"] == IBAN


def test_qr_fills_missing_amount_and_rejects_conflicting_bills(records):
    reader = Reader({**FIELDS, "total": None})
    qr = {"fields": {"total": 108.10}, "errors": []}
    assert process_invoice(reader, TEXT, TEXT, records, qr=qr)["decision"] == "pay"
    disputed = {"fields": {}, "errors": ["Multiple Swiss QR-bills disagree"]}
    assert process_invoice(Reader(FIELDS), TEXT, TEXT, records, qr=disputed)["reason_codes"] == ["qr_invalid"]


@pytest.mark.parametrize(("name", "code"), [
    ("Suisse", "CH"), ("Svizzera", "CH"), ("Allemagne", "DE"), ("France", "FR"),
    ("lussemburgo", "LU"), ("ÖSTERREICH", "AT"), ("Pays-Bas", "NL"), ("it", "IT"),
    ("Unknown", None), ("Paris", None),
])
def test_only_country_field_is_mapped_to_iso(records, name, code):
    fields = {**FIELDS, "issuer_city": "Paris", "issuer_country": name}
    result = process_invoice(Reader(fields), TEXT, TEXT, records)
    assert result["extraction"].issuer.address.country == code
    assert result["extraction"].issuer.address.city == "Paris"
