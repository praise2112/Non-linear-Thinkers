"""Second-OCR text as `second_ocr.py` now writes it, without rerunning PP-OCRv6: the text layer on pages that
have a usable one, the existing PP-OCRv6 page text elsewhere.

Usage: uv run python explore/compose_second_ocr.py <pdf dir> <PP-OCRv6 text dir> <out dir>
An invoice that mixes both kinds of page needs its PP-OCRv6 text split into pages; the script stops if that split
(on the blank line second_ocr.py puts between pages) does not give one part per page.
"""
import sys
from pathlib import Path

import pymupdf

from invoice_pipeline.second_ocr import usable_text

pdf_dir, paddle_dir, out_dir = map(Path, sys.argv[1:4])
out_dir.mkdir(parents=True, exist_ok=True)
counts = {"text layer": 0, "PP-OCRv6": 0, "mixed": 0}
for pdf in sorted(pdf_dir.glob("*.pdf")):
    with pymupdf.open(pdf) as document:
        native = [page.get_text(sort=True).strip() for page in document]
    usable = [usable_text(text) for text in native]
    paddle = (paddle_dir / f"{pdf.stem}.txt").read_text()
    if not any(usable):
        text, kind = paddle, "PP-OCRv6"
    else:
        kind = "text layer" if all(usable) else "mixed"
        paddle_pages = paddle.rstrip("\n").split("\n\n") if kind == "mixed" else []
        if kind == "mixed" and len(paddle_pages) != len(native):
            sys.exit(f"{pdf.stem}: {len(paddle_pages)} PP-OCRv6 parts for {len(native)} pages")
        pages = [text if ok else paddle_pages[index] for index, (text, ok) in enumerate(zip(native, usable))]
        text = "\n\n".join(pages) + "\n"
    (out_dir / f"{pdf.stem}.txt").write_text(text)
    counts[kind] += 1
print(out_dir.name, counts)
