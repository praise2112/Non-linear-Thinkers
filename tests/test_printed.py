from datetime import date

import pytest

from invoice_pipeline.printed import is_printed_amount, parse_amount, parse_date


@pytest.mark.parametrize(
    ("printed", "expected"),
    [
        ("1'234.50", 1234.5),
        ("1’234.50", 1234.5),
        ("1.234,50", 1234.5),
        ("1 234,50", 1234.5),
        ("1,234.50", 1234.5),
        ("CHF 845.–", 845.0),
        ("Fr. 845.-", 845.0),
        ("EUR 26,998.00", 26998.0),
        ("12.500", 12500.0),
        ("78.75", 78.75),
        ("102 106,4", 102106.4),
        ("-120.00", -120.0),
    ],
)
def test_amounts_read_as_printed_in_swiss_and_eu_formats(printed, expected):
    assert parse_amount(printed) == expected


@pytest.mark.parametrize("printed", [None, "", "n/a", "\u2014"])
def test_missing_amount_is_none(printed):
    assert parse_amount(printed) is None


@pytest.mark.parametrize(
    ("printed", "expected"),
    [
        ("15.12.2025", date(2025, 12, 15)),
        ("15/12/2025", date(2025, 12, 15)),
        ("2025-12-15", date(2025, 12, 15)),
        ("15. Dezember 2025", date(2025, 12, 15)),
        ("15 décembre 2025", date(2025, 12, 15)),
        ("15 dicembre 2025", date(2025, 12, 15)),
        ("December 15, 2025", date(2025, 12, 15)),
        ("03.04.25", date(2025, 4, 3)),
        ("181225", date(2025, 12, 18)),
        ("18122025", date(2025, 12, 18)),
    ],
)
def test_dates_read_day_first_in_four_languages(printed, expected):
    assert parse_date(printed) == expected


def test_impossible_date_is_none():
    assert parse_date("31.02.2025") is None


def test_printed_amount_matches_swiss_and_german_forms():
    assert is_printed_amount(12933.6, "ZWISCHENSUMME 12'933.60")
    assert is_printed_amount(1234.5, "Total 1.234,50 EUR")
    assert is_printed_amount(845.0, "CHF 845.–")
    assert not is_printed_amount(13981.22, "ZWISCHENSUMME 12'933.60 MWST 1'047.62")


def test_a_trailing_number_is_not_glued_to_the_amount():
    assert parse_amount("1'234.50 2") == 1234.5


def test_payment_terms_are_not_a_date():
    assert parse_date("30 Tage") is None


def test_whole_amounts_with_a_dash_are_printed():
    assert is_printed_amount(845.0, "Total CHF 845,-")
    assert is_printed_amount(1200.0, "Total 1.200,—")


def test_date_after_a_place_name_is_parsed():
    assert parse_date("Sindos, 2 February 2026") == date(2026, 2, 2)
    assert parse_date("Datum: 04.03.2026") == date(2026, 3, 4)
