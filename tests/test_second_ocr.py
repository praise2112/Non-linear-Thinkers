from invoice_pipeline.second_ocr import reading_order


def line(text, x0, y0, x1, y1):
    return {"text": text, "box": [x0, y0, x1, y1]}


def test_reading_order_joins_boxes_on_one_row_left_to_right():
    lines = [line("CHF", 300, 102, 340, 120), line("Total", 10, 100, 60, 120),
             line("Rechnung", 10, 10, 90, 30)]

    assert [found["text"] for found in reading_order(lines)] == ["Rechnung", "Total", "CHF"]


def test_reading_order_starts_a_new_row_below_half_a_line():
    lines = [line("Basel", 10, 115, 60, 135), line("Muster AG", 200, 100, 280, 120)]

    assert [found["text"] for found in reading_order(lines)] == ["Muster AG", "Basel"]


def test_page_with_a_text_layer_skips_the_ocr(tmp_path):
    import pymupdf

    from invoice_pipeline.second_ocr import transcribe_invoice
    path = tmp_path / "invoice.pdf"
    with pymupdf.open() as document:
        document.new_page().insert_text((40, 40), "Invoice number 0053/2025 payable to Example AG within thirty days")
        document.save(path)
    transcribe_invoice((path, tmp_path))
    assert "0053/2025" in (tmp_path / "invoice.txt").read_text()


def test_sparse_or_garbled_text_layer_is_not_used():
    from invoice_pipeline.second_ocr import usable_text
    assert usable_text("Rechnung Nr. 4411 vom 01.02.2026, zahlbar innert 30 Tagen netto an Weber AG")
    assert not usable_text("Page 1/2")
    assert not usable_text("Rechnung �� Nr. 4411 vom 01.02.2026, zahlbar innert 30 Tagen netto")
