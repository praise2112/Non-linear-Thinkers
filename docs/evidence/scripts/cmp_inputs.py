"""Gather the precomputed OCR, QR and spelling inputs of the comparison invoices into one folder per input kind.

Usage: uv run --with zxing-cpp python explore/cmp_inputs.py <ids csv> <out dir>
Aditya's spelling transcript takes a page's native PDF text when his usable_text accepts it, else our PP-OCRv6 text.
"""
import csv
import json
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "explore/wt_cmp_aditya/src"))
from invoice_pipeline.pdf_qr import decode_pdf  # noqa: E402
from invoice_pipeline.second_ocr import usable_text  # noqa: E402

BAKE = ROOT / "explore/out/ocr_bakeoff"
SOURCES = [(BAKE / "lighton4_hf", BAKE / "paddle_v6"), (BAKE / "heldout_lighton4", BAKE / "paddle_v6_heldout"),
           (BAKE / "fresh_lighton4", BAKE / "paddle_v6_fresh")]
QR = Path("/tmp/claude-1000/s/623872998913/scratchpad/qr_all")

ids = [row["id"] for row in csv.DictReader(open(sys.argv[1]))]
out = Path(sys.argv[2])
for kind in ("text", "second", "qr", "aditya_second"):
    (out / kind).mkdir(parents=True, exist_ok=True)
for invoice_id in ids:
    text_dir, second_dir = next(pair for pair in SOURCES if (pair[0] / f"{invoice_id}.txt").exists())
    paddle = (second_dir / f"{invoice_id}.txt").read_text()
    (out / "text" / f"{invoice_id}.txt").write_text((text_dir / f"{invoice_id}.txt").read_text())
    (out / "second" / f"{invoice_id}.txt").write_text(paddle)
    (out / "qr" / f"{invoice_id}.json").write_text((QR / f"{invoice_id}.json").read_text())
    pdf = ROOT / "data/train" / f"{invoice_id}.pdf"
    with pymupdf.open(pdf) as doc:
        native = [page.get_text(sort=True).strip() for page in doc]
    usable = [usable_text(page) for page in native]
    if all(usable):
        spelling, sources = "\n\n".join(native) + "\n", ["pdf_text"] * len(native)
    elif not any(usable):
        spelling, sources = paddle, ["pp_ocr"] * len(native)
    else:
        sys.exit(f"{invoice_id}: pages mix native and scanned text, {usable}")
    (out / "aditya_second" / f"{invoice_id}.txt").write_text(spelling)
    (out / "aditya_second" / f"{invoice_id}.spelling.json").write_text(json.dumps(sources))
    (out / "aditya_second" / f"{invoice_id}.qr.json").write_text(json.dumps(decode_pdf(pdf)))
    print(invoice_id, text_dir.name, sources)
