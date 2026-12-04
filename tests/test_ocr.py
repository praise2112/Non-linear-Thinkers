import base64
import io
from concurrent.futures import ThreadPoolExecutor

import httpx
import pymupdf
from PIL import Image

from invoice_pipeline.ocr import pending_pdfs, render_page, transcribe_page


def write_pdf(path, *page_sizes):
    document = pymupdf.open()
    for width, height in page_sizes:
        document.new_page(width=width, height=height)
    document.save(path)


def image_size(png_base64):
    return Image.open(io.BytesIO(base64.b64decode(png_base64))).size


def test_large_pages_shrink_to_2048_px_and_small_pages_keep_their_300_dpi_size(tmp_path):
    pdf = tmp_path / "doc.pdf"
    write_pdf(pdf, (595, 842), (144, 72))

    a4, small = render_page(pdf, 0), render_page(pdf, 1)

    assert image_size(a4) == (1447, 2048)
    assert image_size(small) == (600, 300)


def test_invoices_with_a_text_file_are_skipped(tmp_path):
    pdf_dir, out_dir = tmp_path / "pdfs", tmp_path / "ocr"
    pdf_dir.mkdir()
    out_dir.mkdir()
    for invoice_id in ("doc-a", "doc-b", "doc-c"):
        (pdf_dir / f"{invoice_id}.pdf").touch()
    (out_dir / "doc-b.txt").write_text("done")
    (out_dir / "doc-c.txt.part").write_text("cut off mid-write")

    assert [pdf.stem for pdf in pending_pdfs(pdf_dir, out_dir)] == ["doc-a", "doc-c"]


def test_pages_sent_at_once_come_back_in_page_order(tmp_path, monkeypatch):
    import time

    from invoice_pipeline import ocr

    pdf = tmp_path / "doc.pdf"
    write_pdf(pdf, (100, 100), (200, 200), (300, 300))

    def transcribe_page(client, base_url, png_base64):
        width = image_size(png_base64)[0]
        time.sleep(1 / width)
        return f"page {width}", "stop"

    monkeypatch.setattr(ocr, "transcribe_page", transcribe_page)
    with ThreadPoolExecutor() as renderer:
        assert ocr.transcribe_invoice(None, "", pdf, renderer) == "page 417\n\npage 834\n\npage 1250"


def test_a_dropped_connection_is_retried_once():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
        return httpx.Response(200, json={"choices": [{"message": {"content": "page text"}, "finish_reason": "stop"}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert transcribe_page(client, "http://server/v1", "") == ("page text", "stop")
    assert len(calls) == 2
