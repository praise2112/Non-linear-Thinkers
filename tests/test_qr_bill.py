from invoice_pipeline.checks import check_qr
from invoice_pipeline.qr_bill import payment_fields
from utils.models import ExtractedPayment, InvoiceExtraction

IBAN = "CH5604835012345678009"
TEXT = "IBAN CH56 0483 5012 3456 7800 9\nTotal CHF 1'234.50"


def swiss_qr_bill(iban, amount, reference=""):
    lines = [""] * 31
    lines[:4] = ["SPC", "0200", "1", iban]
    lines[18:20] = [amount, "CHF"]
    lines[27:31] = ["QRR" if reference else "NON", reference, "", "EPD"]
    return "\n".join(lines)


def test_swiss_qr_bill_and_epc_payloads_give_the_payment_fields():
    assert payment_fields(swiss_qr_bill(IBAN, "1234.50")) == {"iban": IBAN, "amount": 1234.5, "currency": "CHF", "reference": None}
    epc = "BCD\n002\n1\nSCT\nBANKDEFF\nMuster GmbH\nDE89370400440532013000\nEUR99.90\n\nRF18539007547034"
    assert payment_fields(epc) == {"iban": "DE89370400440532013000", "amount": 99.9, "currency": "EUR", "reference": "RF18539007547034"}
    assert payment_fields("https://example.com") is None


def test_qr_differing_from_a_confirmed_printed_value_fails():
    extraction = InvoiceExtraction(total=1234.5, payment=ExtractedPayment(iban=IBAN))
    redirected = payment_fields(swiss_qr_bill("CH9300762011623852957", "1234.50"))
    assert [hit.rule for hit in check_qr(extraction, [redirected], (TEXT, TEXT))] == ["qr_mismatch"]
    assert check_qr(extraction, [payment_fields(swiss_qr_bill(IBAN, "1234.50"))], (TEXT, TEXT)) == []


def test_qr_never_fires_on_a_read_one_ocr_does_not_print():
    misread = InvoiceExtraction(payment=ExtractedPayment(iban="CH5604835012345678008"))
    qr = payment_fields(swiss_qr_bill(IBAN, ""))
    assert check_qr(misread, [qr], (TEXT.replace("9\n", "8\n"), TEXT)) == []
    assert check_qr(InvoiceExtraction(), [qr], (TEXT,)) == []
