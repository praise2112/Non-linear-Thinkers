"""Simulate a cascade: keep the cheap OCR's prediction unless the pipeline flags it, then take the 4B's.

Usage: uv run python explore/ocr_challenge/cascade.py <cheap csv> <4B csv> <out csv> [--flag not_pay|any]
not_pay: re-OCR with the 4B when the cheap run decided not_pay. any: also when any extracted field is null.
"""
import argparse
import json

import pandas as pd


def flagged(row, flag):
    if row.disposition == "not_pay":
        return True
    if flag == "any":
        extraction = json.loads(row.extraction)
        values = [extraction[k] for k in ("number", "issued_on", "currency", "total", "subtotal")]
        values += [extraction["issuer"][k] for k in ("name", "uid")] + [extraction["payment"]["iban"]]
        return any(value is None for value in values)
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cheap")
    parser.add_argument("expensive")
    parser.add_argument("out")
    parser.add_argument("--flag", choices=["not_pay", "any"], default="not_pay")
    args = parser.parse_args()
    cheap = pd.read_csv(args.cheap).set_index("id")
    expensive = pd.read_csv(args.expensive).set_index("id")
    routed = [invoice_id for invoice_id, row in cheap.iterrows() if flagged(row, args.flag)]
    merged = cheap.copy()
    merged.loc[routed] = expensive.loc[routed]
    merged.reset_index().to_csv(args.out, index=False)
    print(f"{len(routed)} of {len(cheap)} invoices re-OCRed with the 4B ({len(routed) / len(cheap):.0%})")


if __name__ == "__main__":
    main()
