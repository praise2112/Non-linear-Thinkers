import json

import pymupdf
import pytest

from invoice_pipeline.pdf_qr import parse_bill
from invoice_pipeline.second_ocr import transcribe_invoice


def test_spc_fields_and_optional_s1():
    lines = [""] * 32
    lines[:4] = ["SPC", "0200", "1", "CH5604835012345678009"]
    lines[18:20] = ["123.00", "CHF"]
    lines[27:32] = ["NON", "", "", "EPD", r"//S1/10/007\/2025/11/250101/30/626912325"]
    assert parse_bill("\r\n".join(lines)) == {
        "iban": lines[3], "currency": "CHF", "total": 123.0, "reference": None,
        "number": "007/2025", "issued_on": "2025-01-01", "issuer_uid": "CHE-626.912.325",
    }
    lines[18] = ""
    assert "total" not in parse_bill("\n".join(lines))
    assert parse_bill("https://example.com") is None
    with pytest.raises(ValueError):
        parse_bill("SPC\n0200")


def test_native_page_skips_ocr(tmp_path):
    path = tmp_path / "invoice.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 40), "Invoice number 0053/2025 payable to Example AG within thirty days")
        doc.save(path)
    transcribe_invoice((path, tmp_path))
    assert json.loads((tmp_path / "invoice.spelling.json").read_text()) == ["pdf_text"]
    assert "0053/2025" in (tmp_path / "invoice.txt").read_text()
