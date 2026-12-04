from invoice_pipeline.checks import bare_uid, check_sums
from invoice_pipeline.extraction import (
    as_printed_uid,
    clean,
    is_buyer_uid,
    is_invoice_number,
    labelled_only_as_order,
    to_extraction,
    with_legal_form,
    without_glued_tail,
    without_label,
)
from invoice_pipeline.printed import iban_checksum_ok
from invoice_pipeline.totals import TotalsBlock, VatLine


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
    assert as_printed_uid("CHE-111.222.333", text) is None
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


def test_number_label_is_stripped():
    assert without_label("Fattura 0013/2025") == "0013/2025"
    assert without_label("Rechnung Nr. 2024-0005") == "2024-0005"
    assert without_label("INV-2024-0005") == "INV-2024-0005"


def test_legal_form_printed_after_the_name_is_kept():
    text = "Risorse umane Pagani SA\nVia Cantonale 4"
    assert with_legal_form("Risorse umane Pagani", text) == "Risorse umane Pagani SA"
    assert with_legal_form("Weber AG", "Weber AG") == "Weber AG"
    assert with_legal_form("Pagani", "Pagani Sarto") == "Pagani"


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


def test_uid_the_text_never_prints_is_dropped():
    text = "Muster AG\nRechnung 4411\nIhre UID: CHE-030.006.295\nTotal CHF 100.00"
    extraction = to_extraction({"issuer_name": "Muster AG", "issuer_uid": "CHE-123.456.789"}, text)
    assert extraction.issuer.uid is None


def test_beleg_number_is_an_invoice_label():
    assert not labelled_only_as_order("0007/2026", "Geliefert am 26. Mai 2026 · Beleg-Nr. 0007/2026")


def test_label_word_as_number_stays_null():
    text = "# Faktura\nIhre Kundennummer\nC63899\nBeleg-Nr.\n2025-0056\nTotal CHF 100.00"
    extraction = to_extraction({"number": "Faktura"}, text)
    assert extraction.number is None
    assert to_extraction({"number": "2025-0056"}, text).number == "2025-0056"
