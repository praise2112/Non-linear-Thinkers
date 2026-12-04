"""Decode the payment QR code of each invoice PDF (Swiss QR-bill or EPC/SEPA) into <id>.json (`make qr`).

The payload is a check on the printed fields only; it never fills a field.
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf
import zxingcpp

from .ocr import write_text_atomically


def payment_fields(payload: str) -> dict | None:
    """IBAN, amount, currency and reference of a Swiss QR-bill (SPC) or EPC (BCD) payload, else None."""
    lines = [line.strip() for line in payload.splitlines()]
    if lines[0] == "SPC" and len(lines) >= 31 and lines[30] == "EPD":
        amount, currency, reference = lines[18], lines[19], lines[28]
        iban = lines[3]
    elif lines[0] == "BCD" and len(lines) >= 8 and lines[3] == "SCT":
        iban, money = lines[6], lines[7]
        currency, amount = money[:3], money[3:]
        reference = lines[9] if len(lines) > 9 else ""
    else:
        return None
    return {"iban": iban or None, "amount": float(amount) if amount else None,
            "currency": currency or None, "reference": reference or None}


def decode_pdf(path: Path) -> list[dict]:
    """Every distinct payment payload in the PDF, read from 300 dpi grey renders of its pages."""
    found = []
    with pymupdf.open(path) as document:
        for page in document:
            pixmap = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY, alpha=False)
            pixels = pixmap.samples_mv.cast("B", shape=(pixmap.height, pixmap.width))
            for code in zxingcpp.read_barcodes(pixels, formats=zxingcpp.BarcodeFormat.QRCode):
                fields = payment_fields(code.text)
                if fields and fields not in found:
                    found.append(fields)
    return found


def main():
    parser = argparse.ArgumentParser(description="Decode the payment QR codes of invoice PDFs to <id>.json.")
    parser.add_argument("--pdf-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    todo = [pdf for pdf in sorted(args.pdf_dir.glob("*.pdf")) if not (args.out_dir / f"{pdf.stem}.json").exists()]
    with ProcessPoolExecutor(args.workers) as pool:
        for pdf, payloads in zip(todo, pool.map(decode_pdf, todo)):
            write_text_atomically(args.out_dir / f"{pdf.stem}.json", json.dumps(payloads))
    print(f"decoded the payment QR codes of {len(todo)} invoices into {args.out_dir}")


if __name__ == "__main__":
    main()
