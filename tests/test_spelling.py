from invoice_pipeline.spelling import printed_spelling, with_printed_spelling
from utils.models import InvoiceExtraction

SECOND_TEXT = "Weber Kunnststoffe AG\nRue du Lac 4 | 1290 Versoxi\nRechnung Nr. 4411"


def test_autocorrected_typo_takes_the_printed_spelling():
    assert printed_spelling("Weber Kunststoffstoffe AG", SECOND_TEXT) == "Weber Kunnststoffe AG"
    assert printed_spelling("Versoix", SECOND_TEXT) == "Versoxi"


def test_value_printed_in_second_text_is_kept():
    assert printed_spelling("Rue du Lac", SECOND_TEXT) == "Rue du Lac"


def test_case_only_difference_is_kept():
    assert printed_spelling("VERSOXI", SECOND_TEXT) == "VERSOXI"


def test_lookalike_glyph_misread_is_kept():
    assert printed_spelling("Rue de l'Industrie", "53, Rue de I’Industrie") == "Rue de l'Industrie"


def test_no_close_match_keeps_the_value():
    assert printed_spelling("Genève", SECOND_TEXT) == "Genève"
    assert printed_spelling(None, SECOND_TEXT) is None


def test_issuer_name_and_city_are_restored_together():
    extraction = InvoiceExtraction.model_validate({"issuer": {
        "name": "Weber Kunststoffe AG", "address": {"street": "Rue du Lac", "city": "Versoix"}}})
    restored = with_printed_spelling(extraction, SECOND_TEXT)
    assert restored.issuer.name == "Weber Kunnststoffe AG"
    assert restored.issuer.address.city == "Versoxi"
    assert restored.issuer.address.street == "Rue du Lac"


def test_accent_or_spacing_misread_is_kept():
    assert printed_spelling("Neuchâtel", "2000 Neuchatel") == "Neuchâtel"
    assert printed_spelling("Rue du Lac", "Rue duLac 4") == "Rue du Lac"


def test_legal_suffix_in_issuer_address_block_overrides_footer_glyph_error():
    fields = InvoiceExtraction.model_validate({"issuer": {"name": "Esempio Sagi",
        "address": {"street": "Via Alta", "house_number": "8"}}})
    text = "Esempio Sagl\nVia Alta 8\n6900 Lugano\nFooter: Esempio Sagi"
    assert with_printed_spelling(fields, text).issuer.name == "Esempio Sagl"
    assert with_printed_spelling(fields, text.replace("Via Alta", "Via Bassa")).issuer.name == "Esempio Sagi"


def test_postal_city_in_merged_pdf_columns_requires_both_transcripts():
    fields = InvoiceExtraction.model_validate({"issuer": {
        "address": {"zip": "2163", "city": "Luxemburg", "country": "LU"}}})
    native = "2163 Luxembourg EU      VAT LU12345678\nLuxemburg"
    result = with_printed_spelling(fields, native, "2163 Luxembourg\nLuxemburg")
    assert result.issuer.address.city == "Luxembourg"
    assert result.issuer.address.country == "LU"
    assert with_printed_spelling(fields, native, "9999 Luxembourg").issuer.address.city == "Luxemburg"
    assert with_printed_spelling(fields, "2163 Luxemburg", "2163 Luxemburg").issuer.address.city == "Luxemburg"


def test_distant_city_spellings_use_the_same_issuer_address_in_both_readings():
    fields = InvoiceExtraction.model_validate({"issuer": {
        "address": {"street": "Rue Centrale", "zip": "2502", "city": "Biel", "country": "CH"}}})
    address = "Rue Centrale 8\n2502 Bienne"
    assert with_printed_spelling(fields, address, address).issuer.address.city == "Bienne"
    assert with_printed_spelling(fields, "Rue Centrale 8\n2502 Biel", address).issuer.address.city == "Biel"
