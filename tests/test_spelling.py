from invoice_pipeline.spelling import (
    city_after_zip,
    printed_spelling,
    voted_house_number,
    with_printed_spelling,
)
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
    restored = with_printed_spelling(extraction, SECOND_TEXT, "")
    assert restored.issuer.name == "Weber Kunnststoffe AG"
    assert restored.issuer.address.city == "Versoxi"
    assert restored.issuer.address.street == "Rue du Lac"


def test_accent_or_spacing_misread_is_kept():
    assert printed_spelling("Neuchâtel", "2000 Neuchatel") == "Neuchâtel"
    assert printed_spelling("Rue du Lac", "Rue duLac 4") == "Rue du Lac"


def test_city_typo_next_to_the_zip_wins_over_a_correct_spelling_elsewhere():
    text = "Sutter AG\n8902 Urdofr\nGerichtsstand ist Urdorf."
    assert city_after_zip("8902", "Urdorf", text) == "Urdofr"


def test_city_misread_by_ocr_is_kept():
    assert city_after_zip("6600", "Locarno", "6600 Locamo") == "Locarno"
    assert city_after_zip("8808", "Pfäffikon", "8808 Pfaffikon") == "Pfäffikon"


def test_house_number_follows_the_majority_of_both_texts():
    lighton = "Sägereistrasse 18\n8070 Zürich\nSägereistrasse 16"
    paddle = "Sägereistrasse 16\nSägereistrasse 16"
    assert voted_house_number({"Sägereistrasse"}, "18", "8070", (lighton, paddle)) == "16"


def test_house_number_tie_or_zip_keeps_the_answer():
    assert voted_house_number({"Hauptstrasse"}, "5", "8070", ("Hauptstrasse 5", "Hauptstrasse 6")) == "5"
    assert voted_house_number({"Via Roma"}, "133", "8070", ("8070 Via Roma 133", "133 Via Roma")) == "133"


def test_house_number_range_is_kept_as_read():
    assert voted_house_number({"Rue du Lac"}, "12-14", "1290", ("Rue du Lac 12-14", "Rue du Lac 12-14")) == "12-14"
    assert voted_house_number({"Rue du Lac"}, "12", "1290", ("Rue du Lac 12-14", "Rue du Lac 12-14")) == "12"


def test_house_number_votes_count_both_street_spellings():
    lighton = "Rue du Lac 18\nRue du Lac 18"
    assert voted_house_number({"Rue du Lac", "Rue du Laac"}, "18", "1290", (lighton, "Rue du Laac 16")) == "18"


def test_legal_form_misread_by_a_lookalike_letter_takes_the_printed_form():
    from invoice_pipeline.spelling import with_legal_form_reading
    texts = ("Tognola & Figli Sagi\nVia ai Ronchi 24", "Tognola & Figli Sagl")
    assert with_legal_form_reading("Tognola & Figli Sagi", texts) == "Tognola & Figli Sagl"
    assert with_legal_form_reading("Weber Logistik", ("Weber Logistik AG",)) == "Weber Logistik"
