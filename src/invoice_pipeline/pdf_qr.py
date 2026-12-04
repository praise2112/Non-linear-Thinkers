"""Decode Swiss QR-bills from rendered PDF pages independently of the OCR models."""

import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from datetime import date
import json
from pathlib import Path
import re

import pymupdf
import zxingcpp

from .ocr import write_text_atomically


def parse_bill(payload: str):
    lines = payload.splitlines()
    if not lines or lines[0] != "SPC":
        return None
    if len(lines) < 31 or lines[1:3] != ["0200", "1"] or lines[30] != "EPD":
        raise ValueError("Malformed Swiss QR-bill header or trailer")
    iban, amount, currency = lines[3], lines[18], lines[19]
    kind, reference = lines[27:29]
    if not iban or currency not in {"CHF", "EUR"} or kind not in {"QRR", "SCOR", "NON"}:
        raise ValueError("Invalid Swiss QR-bill payment fields")
    if bool(reference) != (kind != "NON"):
        raise ValueError("Inconsistent Swiss QR-bill reference type and value")
    fields = {"iban": iban, "currency": currency, "reference": reference or None}
    if amount:
        if not re.fullmatch(r"[0-9]{1,9}\.\d{2}", amount):
            raise ValueError("Invalid Swiss QR-bill amount")
        fields["total"] = float(amount)
    if len(lines) > 31 and lines[31].startswith("//S1/"):
        try:
            parts = next(csv.reader([lines[31][5:]], delimiter="/", escapechar='\\',
                                    quoting=csv.QUOTE_NONE, strict=True))
        except csv.Error as exc:
            raise ValueError("Invalid escape in Swico S1 billing information") from exc
        if len(parts) % 2:
            raise ValueError("Incomplete Swico S1 tag")
        keys = parts[::2]
        if keys != sorted(set(keys)) or any(not re.fullmatch(r"\d{2}", k) for k in keys):
            raise ValueError("Invalid or duplicate Swico S1 tag")
        tags = dict(zip(keys, parts[1::2]))
        if tags.get("10"):
            fields["number"] = tags["10"]
        if tags.get("11"):
            raw = tags["11"]
            if not re.fullmatch(r"\d{6}", raw):
                raise ValueError("Invalid Swico invoice date")
            fields["issued_on"] = date(2000 + int(raw[:2]), int(raw[2:4]), int(raw[4:])).isoformat()
        if tags.get("30"):
            uid = tags["30"]
            if not re.fullmatch(r"\d{9}", uid):
                raise ValueError("Invalid Swico issuer UID")
            fields["issuer_uid"] = f"CHE-{uid[:3]}.{uid[3:6]}.{uid[6:]}"
    return fields


def decode_pdf(path: Path):
    bills, errors = [], []
    with pymupdf.open(path) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY, alpha=False)
            pixels = pix.samples_mv.cast("B", shape=(pix.height, pix.width))
            for code in zxingcpp.read_barcodes(pixels, formats=zxingcpp.QRCode):
                if not code.bytes.startswith(b"SPC"):
                    continue
                try:
                    fields = parse_bill(code.bytes.decode("utf-8-sig"))
                except ValueError as exc:
                    errors.append(f"page {page.number + 1}: {exc}")
                    continue
                if fields is not None and fields not in bills:
                    bills.append(fields)
    if len(bills) > 1:
        errors.append("Multiple Swiss QR-bills disagree")
    return {"fields": bills[0] if len(bills) == 1 and not errors else {}, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    todo = [p for p in sorted(args.pdf_dir.glob("*.pdf")) if not (args.out_dir / (p.stem + ".qr.json")).exists()]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for pdf, result in zip(todo, pool.map(decode_pdf, todo)):
            write_text_atomically(args.out_dir / (pdf.stem + ".qr.json"), json.dumps(result))
    print(f"Scanned {len(todo)} invoices for Swiss QR-bills", flush=True)


if __name__ == "__main__":
    main()
