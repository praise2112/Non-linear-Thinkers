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
