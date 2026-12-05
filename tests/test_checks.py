import sqlite3
from datetime import date

from invoice_pipeline.checks import bare_uid, check_sums
from invoice_pipeline.extraction import (
    as_printed_uid,
    clean,
    due_from_terms,
    is_buyer_uid,
    is_iban_shaped,
    is_invoice_number,
    is_payment_reference,
    labelled_only_as_order,
    reask_country,
    reask_currency,
    reask_iban,
    with_legal_form,
    without_glued_tail,
    without_label,
)
from invoice_pipeline.printed import iban_checksum_ok
from invoice_pipeline.totals import TotalsBlock, VatLine, is_labelled_total, with_totals_subtotal
from utils.constants import Country, Currency
from utils.models import ExtractedPayment, InvoiceExtraction


def totals(subtotal, lines, total):
    return TotalsBlock(subtotal=subtotal, vat_lines=[VatLine(*line) for line in lines], total=total)


def test_consistent_totals_pass():
    assert check_sums(totals(78.75, [(8.1, 78.75, 6.38)], 85.13)) == []


def test_multi_rate_totals_pass():
    assert check_sums(totals(1000.0, [(8.1, 800.0, 64.8), (2.6, 200.0, 5.2)], 1070.0)) == []


def test_vat_printed_but_not_added_fails():
    hits = check_sums(totals(78.75, [(8.1, 78.75, 6.38)], 78.75))
    assert [hit.rule for hit in hits] == ["sums_wrong"]


def test_total_with_an_extra_digit_fails():
    assert check_sums(totals(2497.5, [(8.1, 2497.5, 202.3)], 26998.0))


def test_vat_amount_wrong_for_its_rate_fails():
    assert check_sums(totals(1000.0, [(8.1, 1000.0, 91.0)], 1091.0))


def test_subtotal_disagreeing_with_vat_bases_fails():
    assert check_sums(totals(5267.65, [(8.1, 4574.65, 370.55), (2.6, 792.0, 20.59)], 5658.79))


def test_iban_checksum():
    assert iban_checksum_ok("CH5604835012345678009")
    assert not iban_checksum_ok("CH5731967133140805162")
    assert not iban_checksum_ok("CHS331639044375642167")


def test_buyer_uid_is_recognised_in_any_format():
    assert is_buyer_uid("CHE-030.006.295 MWST")
    assert is_buyer_uid("CHE 030 006 295")
    assert not is_buyer_uid("CHE-703.932.168")


def test_uid_copy_with_garbled_prefix_takes_the_printed_form():
    text = "Sutter Folien GmbH\nUID-Nr.: CHE-873.935.379\nMWST 8.1%"
    assert as_printed_uid("CH-873.935.379", text) == "CHE-873.935.379"
    assert as_printed_uid("CHE-111.222.333", text) == "CHE-111.222.333"
    assert as_printed_uid(None, text) is None


def test_number_printed_only_as_order_is_dropped():
    text = "INVOICE DATE 17.08.2025\n**YOUR ORDER** B-53316\nLINE CODE SERVICE"
    assert labelled_only_as_order("B-53316", text)
    assert not labelled_only_as_order("B-53316", text + "\nRechnung B-53316")
    assert not labelled_only_as_order("0058/2025", "<td>0058/2025</td>")


def test_blacked_out_value_is_null():
    assert clean("UID- [redacted]") is None
    assert clean(" CHE-123.456.789 ") == "CHE-123.456.789"


def test_label_word_is_not_an_invoice_number():
    assert not is_invoice_number("Rechnung", "## Rechnung\nDatum 01.02.2026")
    assert is_invoice_number("2024-0005", "# Faktura\n<td>2024-0005</td>")


class AnswersWith:
    def __init__(self, answer):
        self.answer = answer
        self.calls = 0

    def json_answer(self, system, user, schema, max_tokens):
        self.calls += 1
        return self.answer


class AnswersNullThenWith:
    def __init__(self, answer):
        self.answer = answer
        self.follow_ups = []

    def json_answer(self, system, user, schema, max_tokens, follow_up=None):
        self.follow_ups.append(follow_up)
        return self.answer if follow_up else {"iban": None}


def test_iban_reask_asks_once_more_with_the_printed_iban_shapes_after_a_null():
    client = AnswersNullThenWith({"iban": "IE86 VOBD 8521 8108 3993 10"})
    text = "Kindly remit Fr. 716.70 to IE86 VOBD 8521 8108 3993 10 by 20/04/2026."
    assert reask_iban(client, text) == "IE86 VOBD 8521 8108 3993 10"
    assert "IE86 VOBD 8521 8108 3993 10" in client.follow_ups[1][1]


def test_currency_reask_replaces_a_currency_the_invoice_never_prints():
    client = AnswersWith({"currency": "EUR"})
    assert reask_currency(client, Currency.CHF, "Total\n€ 1 848.51") == Currency.EUR


def test_currency_reask_keeps_a_printed_currency_without_asking():
    client = AnswersWith({"currency": "EUR"})
    assert reask_currency(client, Currency.CHF, "Total CHF 1'848.51\nGesamt € 1'700") == Currency.CHF
    assert client.calls == 0


def test_currency_reask_ignores_an_answer_the_text_does_not_print():
    client = AnswersWith({"currency": "CHF"})
    assert reask_currency(client, Currency.CHF, "Total EUR 20'028.77") == Currency.CHF


def test_payment_reference_is_a_printed_qr_or_rf_reference():
    printed = "Referenz 21 00000 00003 13947 14300 09017\nRF18 5390 0754 7034"
    assert is_payment_reference("210000000003139471430009017", printed)
    assert is_payment_reference("RF18 5390 0754 7034", printed)
    assert not is_payment_reference("Rechnung 00066", "Rechnung 00066")
    assert not is_payment_reference(None, printed)
    assert not is_payment_reference("RF20240001", "Rechnung 2024-0001")
    assert is_payment_reference("RF18 5390 0754 7034", "<td>RF18 5390</td><td>0754 7034</td>")


def test_totals_subtotal_replaces_a_line_item_taken_as_subtotal():
    text = "Pos 1 30.515,40\nTotal exkl. USt. 38.234,40\nMWST 3'097.- \nTotal 41.331,40"
    extraction = InvoiceExtraction(subtotal=30515.4, total=41331.4)
    totals = TotalsBlock(subtotal=38234.4, vat_lines=[], total=41331.4)
    assert with_totals_subtotal(extraction, totals, text).subtotal == 38234.4


def test_totals_subtotal_is_ignored_when_it_copies_the_total():
    text = "Net amount 191'935.-\nTotal incl. VAT 207'481.74"
    extraction = InvoiceExtraction(subtotal=191935.0, total=207481.74)
    totals = TotalsBlock(subtotal=207481.74, vat_lines=[], total=207481.74)
    assert with_totals_subtotal(extraction, totals, text).subtotal == 191935.0


def test_number_label_is_stripped():
    assert without_label("Fattura 0013/2025") == "0013/2025"
    assert without_label("Rechnung Nr. 2024-0005") == "2024-0005"
    assert without_label("INV-2024-0005") == "INV-2024-0005"


def test_iban_shape_rejects_a_copied_payment_reference():
    assert is_iban_shaped("CH93 0076 2011 6238 5295 7")
    assert not is_iban_shaped("RF96 0678 6753 5063")
    assert not is_iban_shaped("38 17195 34673 79036 14828 25810")


def test_due_date_is_issue_date_plus_printed_terms():
    client = AnswersWith({"days": 30})
    assert due_from_terms(client, date(2025, 6, 21), "Zahlbar innert 30 Tagen netto.") == date(2025, 7, 21)


def test_due_date_ignores_a_term_the_text_does_not_print():
    client = AnswersWith({"days": 45})
    assert due_from_terms(client, date(2025, 6, 21), "Zahlbar innert 30 Tagen netto.") is None


def test_legal_form_printed_after_the_name_is_kept():
    text = "Risorse umane Pagani SA\nVia Cantonale 4"
    assert with_legal_form("Risorse umane Pagani", text) == "Risorse umane Pagani SA"
    assert with_legal_form("Weber AG", "Weber AG") == "Weber AG"
    assert with_legal_form("Pagani", "Pagani Sarto") == "Pagani"


def test_country_reask_follows_the_postal_prefix():
    client = AnswersWith({"country": "FR"})
    assert reask_country(client, Country.CH, "74100", "Avenue Foch 65\nF-74100 Annemasse") == Country.FR


def test_country_reask_skips_an_answer_matching_the_prefix():
    client = AnswersWith({"country": "FR"})
    assert reask_country(client, Country.CH, "8001", "CH-8001 Zürich") == Country.CH
    assert client.calls == 0


def test_labelled_total_reads_the_amounts_own_line_first():
    text = "Subtotal CHF 5'350.00\nVAT amount 0.00\n**Total due CHF 5'350.00**"
    assert is_labelled_total(5350.0, text)


def test_labelled_total_reads_the_label_cell_of_a_table_row():
    assert is_labelled_total(12735.0, "<td>Totale</td>\n<td>12 735.00</td>")
    assert not is_labelled_total(12735.0, "<td>Imponibile</td>\n<td>12 735.00</td>")


def test_glued_iban_tail_is_cut_but_a_printed_bad_iban_is_kept():
    assert without_glued_tail("CH9300762011623852957X") == "CH9300762011623852957"
    assert without_glued_tail("CH9300762011603852957") == "CH9300762011603852957"


def test_label_word_at_the_start_of_a_number_is_kept():
    assert without_label("INVOICE-2024-01") == "INVOICE-2024-01"
    assert without_label("Fattura 0013/2025") == "0013/2025"


def test_legal_form_is_not_taken_from_the_next_line():
    assert with_legal_form("Weber Logistik", "Weber Logistik\nSE-114 55 Stockholm") == "Weber Logistik"


def test_vendor_uid_matches_despite_ocr_punctuation():
    assert bare_uid("CHE-801129.095") == bare_uid("CHE-801.129.095 MWST") == "CHE801129095"


def test_buyer_address_is_asked_again():
    from invoice_pipeline.extraction import is_buyer_address
    from utils.models import ExtractedAddress
    assert is_buyer_address(ExtractedAddress(street="Austrasse", house_number="39", zip="4052", city="Basel"))
    assert not is_buyer_address(ExtractedAddress(street="Austrasse", house_number="11", zip="4051", city="Basel"))


def test_uid_the_text_never_prints_is_dropped():
    from invoice_pipeline.extraction import extract
    text = "Muster AG\nRechnung 4411\nIhre UID: CHE-030.006.295\nTotal CHF 100.00"
    extraction = extract(AnswersWith({"issuer_name": "Muster AG", "issuer_uid": "CHE-123.456.789"}), text)
    assert extraction.issuer.uid is None


def test_balance_due_and_net_a_payer_label_a_total():
    assert is_labelled_total(1000.0, "Balance due CHF 1'000.00")
    assert is_labelled_total(1000.0, "Net à payer 1000,00")
    assert not is_labelled_total(1000.0, "Total net HT 1000,00")


def test_beleg_number_is_an_invoice_label():
    assert not labelled_only_as_order("0007/2026", "Geliefert am 26. Mai 2026 · Beleg-Nr. 0007/2026")


def test_label_word_as_number_stays_null_when_the_reask_finds_none_either():
    from invoice_pipeline.extraction import extract
    text = "# Faktura\nIhre Kundennummer\nC63899\nBeleg-Nr.\n2025-0056\nTotal CHF 100.00"
    extraction = extract(AnswersWith({"number": "Faktura"}), text)
    assert extraction.number is None
    assert extract(AnswersWith({"number": "2025-0056"}), text).number == "2025-0056"


def test_null_number_is_not_asked_again():
    from invoice_pipeline.extraction import reask_number
    client = AnswersWith({"number": "2025-0056"})
    assert reask_number(client, None, "Beleg-Nr.\n2025-0056") is None
    assert client.calls == 0
    assert reask_number(client, "Faktura", "Beleg-Nr.\n2025-0056") == "2025-0056"


def test_base_printed_on_a_zero_rate_line_completes_the_vat_bases():
    text = "Montant hors TVA 89 941,75\nTVA 0 % de 228,00 = 0,00\nTVA 8,1 % de 89 713,75 = 7 266,81"
    block = totals(89941.75, [(8.1, 89713.75, 7266.81)], 97208.56)
    assert check_sums(block, text) == []
    assert check_sums(block, text.replace("TVA 0 %", "Rabatt")) != []


def test_uid_missing_a_dot_takes_the_printed_form():
    from invoice_pipeline.extraction import extract
    text = "Muster AG\nRechnung 4411\nUID: CHE-801129.095\nTotal CHF 100.00"
    extraction = extract(AnswersWith({"issuer_name": "Muster AG", "issuer_uid": "CHE-801129.095"}), text)
    assert extraction.issuer.uid == "CHE-801.129.095"


def test_irish_routing_key_keeps_its_printed_code():
    from invoice_pipeline.extraction import with_eircode_tail
    assert with_eircode_tail("V94", "Dock Road\nLimerick V94 T9PX") == "V94 T9PX"
    assert with_eircode_tail("8001", "8001 Zürich") == "8001"
    assert with_eircode_tail("V94", "Order XV94 A1CD\nLimerick V94 T9PX") == "V94 T9PX"


def test_net_total_that_closes_the_sum_replaces_a_vat_base_taken_as_subtotal():
    from invoice_pipeline.totals import with_net_total_subtotal
    text = "<td>0 %</td><td>57.50</td>\n<td>8.1 %</td><td>53'850.00</td><td>4'361.85</td>\nNet total 53'907.50\nTotal CHF 58'269.35"
    extraction = InvoiceExtraction(subtotal=53850.0, total=58269.35)
    assert with_net_total_subtotal(extraction, text).subtotal == 53907.5
    assert with_net_total_subtotal(extraction.model_copy(update={"subtotal": 53907.5}), text).subtotal == 53907.5


def test_net_labelled_subtotal_equal_to_the_total_is_taken():
    text = "MWST 8.1% 1'830.00\nTotal netto 23'031.30\nTotal CHF 23'031.30"
    extraction = InvoiceExtraction(subtotal=22606.5, total=23031.3)
    totals = TotalsBlock(subtotal=23031.3, vat_lines=[], total=23031.3)
    assert with_totals_subtotal(extraction, totals, text).subtotal == 23031.3


def test_null_number_is_asked_from_a_table_column_headed_as_the_number():
    from invoice_pipeline.extraction import reask_column_number
    text = "<table><tr><th>Data</th><th>N° documento</th></tr><tr><td>01.02.2026</td><td>00011</td></tr></table>"
    assert reask_column_number(AnswersWith({"number": "00011"}), text) == "00011"
    client = AnswersWith({"number": "00011"})
    assert reask_column_number(client, "Fattura\n00011") is None
    assert client.calls == 0



def test_zero_rate_base_in_a_table_row_split_over_lines_completes_the_bases():
    text = "<tr>\n<td>0 %</td>\n<td>57.50</td>\n<td>0.00</td>\n</tr>\n<tr><td>8.1 %</td><td>53'850.00</td><td>4'361.85</td></tr>"
    block = totals(53907.5, [(8.1, 53850.0, 4361.85)], 58269.35)
    assert check_sums(block, text) == []


def test_one_vat_base_taken_as_subtotal_becomes_the_printed_net_total():
    from invoice_pipeline.totals import with_summed_bases_subtotal
    block = totals(150.0, [(8.1, 100.0, 8.1), (2.6, 50.0, 1.3)], 159.4)
    extraction = InvoiceExtraction(subtotal=100.0, total=159.4)
    text = "<tr><td>8.1 %</td><td>100.00</td><td>8.10</td></tr>\n2.6 % 50.00 1.30\n<tr><td>Net total</td><td>CHF 150.00</td></tr>\nTotal 159.40"
    assert with_summed_bases_subtotal(extraction, block, text).subtotal == 150.0
    assert with_summed_bases_subtotal(extraction, block, text.replace("150.00", "149.00")).subtotal == 100.0
    assert with_summed_bases_subtotal(extraction, block, text.replace("Net total", "Order total")).subtotal == 100.0
    assert with_summed_bases_subtotal(extraction, block, text + "\nNet total 100.00").subtotal == 100.0


def no_records(tmp_path):
    from invoice_pipeline.checks import Records
    path = tmp_path / "records.sqlite"
    with sqlite3.connect(path) as connection:
        connection.executescript("create table vendors (uid, iban, vendor_key); create table blacklist (uid, iban, name, reason);"
                                 "create table paid_invoices (vendor_key, invoice_number);")
    return Records(path)


def test_payment_reference_with_wrong_check_digits_fails(tmp_path):
    from invoice_pipeline.checks import check
    records = no_records(tmp_path)

    def rules(reference):
        payment = ExtractedPayment(iban="CH5604835012345678009", reference=reference)
        return {hit.rule for hit in check(InvoiceExtraction(payment=payment), records)}
    assert "reference_checksum" not in rules("21 00000 00003 13947 14300 09017") | rules("RF18 5390 0754 7034") | rules(None)
    assert "reference_checksum" in rules("210000000003139471430009018")
    assert "reference_checksum" in rules("RF19539007547034")


def test_due_date_before_the_issue_date_fails(tmp_path):
    from invoice_pipeline.checks import check
    records = no_records(tmp_path)

    def rules(issued, due):
        return {hit.rule for hit in check(InvoiceExtraction(issued_on=issued, due_on=due), records)}
    assert "due_before_issue" in rules(date(2026, 2, 10), date(2026, 2, 9))
    assert "due_before_issue" not in rules(date(2026, 2, 10), date(2026, 2, 10)) | rules(date(2026, 2, 10), None)


def test_invoice_number_must_be_printed_as_a_whole_token():
    assert is_invoice_number("2025-0012", "Rechnung Nr. 2025-0012")
    assert not is_invoice_number("2025-001", "Rechnung Nr. 2025-0012")
    assert not is_invoice_number("2025-0013", "Rechnung Nr. 2025-0012")


def test_iban_the_text_never_prints_is_dropped():
    from invoice_pipeline.extraction import is_printed_iban
    text = "IBAN: CH56 0483 5012 3456 7800 9"
    assert is_printed_iban("CH5604835012345678009", text)
    assert not is_printed_iban("CH5604835012345678008", text)
    assert is_printed_iban("CH5604835012345678009", "<td>CH56 0483 5012</td><td>3456 7800 9</td>")


def test_iban_read_among_several_printed_fails_unless_the_vendor_or_a_qr_code_confirms_it(tmp_path):
    from invoice_pipeline.checks import Records, check_printed_ibans
    no_records(tmp_path)
    with sqlite3.connect(tmp_path / "records.sqlite") as connection:
        connection.execute("insert into vendors values ('CHE-123.456.789', 'CH93 0076 2011 6238 5295 7', 'V1')")
    records = Records(tmp_path / "records.sqlite")
    texts = ("IBAN: CH93 0076 2011 6238 5295 7", "Our bank account has changed: pay CH31 0839 0036 5551 2300 4")

    def rules(iban, uid=None, payloads=()):
        extraction = InvoiceExtraction(issuer={"uid": uid}, payment=ExtractedPayment(iban=iban))
        return [hit.rule for hit in check_printed_ibans(extraction, records, list(payloads), texts)]
    assert rules("CH31 0839 0036 5551 2300 4") == ["iban_unconfirmed"]
    assert rules("CH3108390036555123004", uid="CHE-123.456.789") == ["iban_unconfirmed"]
    assert rules("CH3108390036555123004", payloads=[{"iban": "CH31 0839 0036 5551 2300 4"}]) == []
    assert rules("CH9300762011623852957", uid="CHE-123.456.789") == []

def test_one_iban_printed_in_several_places_passes(tmp_path):
    from invoice_pipeline.checks import check_printed_ibans
    texts = ("IBAN: CH56 0483 5012 3456 7800 9", "Konto CH5604835012345678009X\nRF18 5390 0754 7034")
    extraction = InvoiceExtraction(payment=ExtractedPayment(iban="CH5604835012345678009"))
    assert check_printed_ibans(extraction, no_records(tmp_path), [], texts) == []
