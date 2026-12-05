import sqlite3
import threading
from datetime import date
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import httpx
import pymupdf
import pytest

from invoice_pipeline import decision, extraction
from invoice_pipeline.checks import Records, RuleHit
from invoice_pipeline.decision import decide_by_code, explain_holds
from invoice_pipeline.demo import (
    RECORD_RULES,
    Demo,
    ObservedClient,
    SwitchedReader,
    call_name,
    handler_for,
    page_boxes,
    parse_decider,
    plain_lines,
    printed_line,
    rules_off,
    sample_pdfs,
)
from invoice_pipeline.llm import REPAIR
from invoice_pipeline.totals import TOTALS_SYSTEM
from utils.constants import Country

LINES = plain_lines(
    "## Muster AG\nBahnhofstrasse 12\n4052 Basel\nKundennummer 12\n"
    "<table><tr><td>Rechnungsdatum</td><td>15.11.2025</td></tr></table>\n"
    "<tr><td>Total CHF</td><td>1'234.50</td></tr>\nIBAN CH56 0483 5012 3456 7800 9"
)


def test_table_cells_read_as_one_line_split_by_bars_without_markup():
    assert LINES[0] == "Muster AG"
    assert LINES[4] == "Rechnungsdatum | 15.11.2025"


def test_each_value_is_found_on_the_line_that_prints_it():
    assert printed_line(1234.5, LINES) == 5
    assert printed_line(date(2025, 11, 15), LINES) == 4
    assert printed_line("CH5604835012345678009", LINES) == 6
    assert printed_line("Basel", LINES) == 2


def test_a_short_number_is_found_beside_its_neighbour_value():
    assert printed_line("12", LINES, near="Bahnhofstrasse") == 1
    assert printed_line("12", LINES) == 1
    assert printed_line("2", LINES) is None


def test_values_the_text_does_not_print_have_no_line():
    assert printed_line(99.0, LINES) is None
    assert printed_line(None, LINES) is None
    assert printed_line(Country.CH, LINES) is None


def test_calls_are_named_by_their_prompt_and_turn():
    def messages(system, user="invoice", turns=0):
        return [{"role": "system", "content": system}, {"role": "user", "content": user}] + [{}] * turns

    assert call_name(messages(TOTALS_SYSTEM)) == "totals read"
    assert call_name(messages(TOTALS_SYSTEM, turns=2)) == "totals re-check"
    assert call_name(messages(extraction.IBAN_SYSTEM, turns=2)) == "IBAN re-ask, second turn"
    assert call_name(messages(decision.SYSTEM, f"x\n\n{REPAIR}")) == "decision, asked again for valid JSON"


def test_a_forgetting_client_asks_the_gateway_again_for_a_repeated_request(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LLM_API_KEY", "unused")
    reader = ObservedClient("apertus-v1-5-8b", tmp_path, forget=True)
    reply = SimpleNamespace(model="apertus-v1-5-8b", usage=None,
                            choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content='{"a": 1}'))])
    reader.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: reply)))
    for _ in range(2):
        assert reader.json_answer("system", "invoice", {}, max_tokens=50) == {"a": 1}
    assert reader.gateway_calls == 2
    assert not list(tmp_path.glob("*.json"))


def replay_demo(tmp_path, monkeypatch) -> tuple[Demo, object]:
    """A demo replaying texts from tmp_path, with a fake gateway that decides not_pay, and a one-page PDF."""
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LLM_API_KEY", "unused")
    pdf = tmp_path / "doc-1.pdf"
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "Muster AG, Rechnung")
    document.save(pdf)
    records = tmp_path / "records.sqlite"
    with sqlite3.connect(records) as connection:
        connection.executescript("create table vendors (uid, iban, vendor_key); create table blacklist (uid, iban, name, reason);"
                                 "create table paid_invoices (vendor_key, invoice_number);")
    reader = ObservedClient("apertus-v1-5-8b", tmp_path / "cache")

    def create(messages, **_):
        content = '{"reason": "No IBAN is printed.", "decision": "not_pay"}' if messages[0]["content"] == decision.SYSTEM else "{}"
        return SimpleNamespace(model="apertus-v1-5-8b", usage=None,
                               choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=content))])

    reader.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return Demo({"apertus-v1-5-8b": reader}, Records(records), None, tmp_path, None, None, tmp_path), pdf


def test_a_replayed_invoice_streams_every_stage_then_done(tmp_path, monkeypatch):
    demo, pdf = replay_demo(tmp_path, monkeypatch)
    (tmp_path / "doc-1.txt").write_text("Muster AG\nRechnung\n")
    events = []
    demo.run(pdf, events.append)

    stages = [event["stage"] for event in events if event["stage"] not in ("call", "qr", "second_text", "boxes")]
    assert stages == ["pdf", "ocr_text", "totals_read", "fields_read", "extraction", "checks", "decision", "result", "done"]
    assert events[-1]["calls"] == events[-1]["gateway_calls"] > 2
    checks = next(event for event in events if event["stage"] == "checks")
    assert {hit["rule"] for hit in checks["hits"]} == {"missing_field"}


def test_an_invoice_that_cannot_be_read_ends_with_an_error_then_done(tmp_path, monkeypatch):
    demo, pdf = replay_demo(tmp_path, monkeypatch)
    events = []
    demo.run(pdf, events.append)

    assert [event["stage"] for event in events][-2:] == ["error", "done"]
    assert "doc-1.txt" in events[-2]["message"]


def test_the_page_lists_and_serves_only_the_sample_pdfs_and_their_previews(tmp_path):
    with pymupdf.open() as document:
        document.new_page().insert_text((72, 72), "Muster AG, Rechnung")
        document.save(tmp_path / "doc-a.pdf")
    (tmp_path / "notes.txt").write_text("not a sample")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(None, sample_pdfs(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        assert httpx.get(f"{base}/samples").json() == ["doc-a.pdf"]
        assert httpx.get(f"{base}/samples/doc-a.pdf").content == (tmp_path / "doc-a.pdf").read_bytes()
        assert httpx.get(f"{base}/previews/doc-a.pdf").headers["Content-Type"] == "image/jpeg"
        assert httpx.get(f"{base}/samples/notes.txt").status_code == 404
        assert httpx.get(f"{base}/previews/notes.txt").status_code == 404
        assert httpx.get(f"{base}/samples/../tests/test_demo.py").status_code == 404
    finally:
        server.shutdown()


def test_a_run_with_an_apertus_model_outside_the_allowlist_is_refused():
    demo = SimpleNamespace(readers={"apertus-v1-5-8b": None}, default_model="apertus-v1-5-8b")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(demo, {}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        response = httpx.post(f"http://127.0.0.1:{server.server_port}/run", content=b"%PDF-a",
                              headers={"X-Filename": "doc-a.pdf", "X-Model": "gpt-4o"})
        assert response.status_code == 400
    finally:
        server.shutdown()


def test_a_run_switching_off_a_part_outside_the_allowlist_is_refused():
    demo = SimpleNamespace(readers={"apertus-v1-5-8b": None}, default_model="apertus-v1-5-8b")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(demo, {}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        response = httpx.post(f"http://127.0.0.1:{server.server_port}/run", content=b"%PDF-a",
                              headers={"X-Filename": "doc-a.pdf", "X-Off": "totals,decision"})
        assert response.status_code == 400
    finally:
        server.shutdown()


def test_switched_off_calls_are_answered_without_apertus_and_the_first_totals_read_stands():
    asked = []
    reader = SimpleNamespace(json_answer=lambda system, *_, **__: asked.append(system) or {"asked": True})
    without_reasks = SwitchedReader(reader, frozenset({"reasks"}))

    assert without_reasks.json_answer(extraction.UID_SYSTEM, "lines", {}, 60) == {}
    assert without_reasks.json_answer(TOTALS_SYSTEM, "invoice", {}, 600, follow_up=('{"total": "12.50"}', "check")) == {"total": "12.50"}
    assert without_reasks.json_answer(TOTALS_SYSTEM, "invoice", {}, 600) == {"asked": True}
    assert SwitchedReader(reader, frozenset({"totals"})).json_answer(TOTALS_SYSTEM, "invoice", {}, 600) == {}
    assert asked == [TOTALS_SYSTEM]
    assert rules_off(frozenset({"records", "iban_check"})) == RECORD_RULES | {"iban_unconfirmed"}


def test_a_replayed_invoice_with_parts_off_says_so_and_skips_their_work(tmp_path, monkeypatch):
    demo, pdf = replay_demo(tmp_path, monkeypatch)
    (tmp_path / "doc-1.txt").write_text("Muster AG\nRechnung\n")
    events = []
    demo.run(pdf, events.append, off=frozenset({"qr", "second_ocr", "totals"}))

    by_stage = {event["stage"]: event for event in events}
    assert by_stage["pdf"]["off"] == ["qr", "second_ocr", "totals"]
    assert by_stage["qr"]["off"] and by_stage["second_text"]["off"]
    assert "totals read" not in [event["name"] for event in events if event["stage"] == "call"]
    assert by_stage["done"]["stage"] == "done" and "error" not in by_stage


def test_with_the_apertus_decision_off_code_holds_on_any_failed_check_and_names_it(tmp_path, monkeypatch):
    demo, pdf = replay_demo(tmp_path, monkeypatch)
    (tmp_path / "doc-1.txt").write_text("Muster AG\nRechnung\n")
    events = []
    demo.run(pdf, events.append, off=frozenset({"apertus_decision"}))

    result = next(event for event in events if event["stage"] == "result")
    assert result["decision"] == "not_pay"
    assert result["apertus_reason"].startswith("missing_field: ")
    assert "decision" not in [event["name"] for event in events if event["stage"] == "call"]
    assert decide_by_code([]).decision == "pay"


def test_with_code_deciding_apertus_is_asked_only_to_word_a_hold_and_cannot_turn_it_into_pay():
    asked = []

    def answer(system, user, schema, max_tokens, follow_up=None):
        asked.append(system)
        return {"decision": "pay", "reason": "The IBAN differs from the vendor record."}

    client = SimpleNamespace(json_answer=answer)
    extraction = SimpleNamespace(model_dump_json=lambda indent: "{}")
    assert explain_holds(client, extraction, []).decision == "pay"
    assert asked == []
    held = explain_holds(client, extraction, [RuleHit("iban_mismatch", "CH56 against CH93")])
    assert (held.decision, held.reason) == ("not_pay", "The IBAN differs from the vendor record.")
    assert asked == [decision.SYSTEM]
    assert parse_decider(None) == "apertus"
    with pytest.raises(ValueError):
        parse_decider("gpt")


def test_a_printed_line_gets_its_box_from_the_text_layer_else_from_ocr_else_none(tmp_path):
    pdf = tmp_path / "doc-1.pdf"
    with pymupdf.open() as document:
        document.new_page(width=600, height=800).insert_text((60, 80), "Total CHF 1'234.50 " * 3)
        document.new_page(width=600, height=800)
        document.new_page(width=600, height=800)
        document.save(pdf)
    scanned = [{"text": "IBAN CH56 0483", "box": [0.1, 0.5, 0.6, 0.52]}]

    digital, from_ocr, without = page_boxes(pdf, [None, scanned])
    assert digital[0]["text"].startswith("Total CHF 1'234.50")
    assert digital[0]["box"][0] == 0.1 and 0.08 < digital[0]["box"][3] < 0.11
    assert from_ocr == scanned
    assert without == []
