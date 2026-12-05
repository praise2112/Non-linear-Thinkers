"""Score OCR text dirs on the bake-off sample: does each true field value appear verbatim?

Usage: uv run python explore/ocr_bakeoff/score.py [--ids CSV] <name>=<dir of <id>.txt> [...]
The ids CSV needs id and capture columns; default: the 40-invoice sample.
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
FIELDS = ["iban", "uid", "number", "total", "subtotal", "reference", "issuer_name"]


def squash(text):
    return re.sub(r"[\s'’`]", "", text or "").upper()


def amount_forms(value):
    whole, cents = f"{value:.2f}".split(".")
    grouped = f"{int(whole):,}"
    forms = {f"{whole}.{cents}", f"{whole},{cents}", f"{grouped}.{cents}", f"{grouped.replace(',', '.')},{cents}"}
    if cents == "00":
        forms |= {f"{whole}.-", f"{whole}.–", f"{grouped}.-", f"{grouped.replace(',', '.')}.–"}
    return {squash(form) for form in forms}


def true_forms(extraction):
    issuer, payment = extraction["issuer"], extraction["payment"]
    forms = {
        "iban": {squash(payment.get("iban"))},
        "uid": {re.sub(r"\D", "", issuer.get("uid") or "")},
        "number": {squash(extraction.get("number"))},
        "reference": {squash(payment.get("reference"))},
        "issuer_name": {squash(issuer.get("name"))},
    }
    for field in ("total", "subtotal"):
        value = extraction.get(field)
        forms[field] = amount_forms(value) if value is not None else {""}
    return {field: values for field, values in forms.items() if values != {""}}


def found(field, forms, text):
    haystack = re.sub(r"\D", "", text) if field == "uid" else squash(text)
    return any(form in haystack for form in forms)


def main():
    specs = sys.argv[1:]
    ids_csv = ROOT / "explore/out/ocr_bakeoff_sample.csv"
    if specs[:1] == ["--ids"]:
        ids_csv, specs = Path(specs[1]), specs[2:]
    sample = pd.read_csv(ids_csv)
    train = pd.read_csv(ROOT / "data/train.csv").set_index("id")
    rows = []
    for spec in specs:
        name, folder = spec.split("=", 1)
        for invoice in sample.itertuples():
            path = Path(folder) / f"{invoice.id}.txt"
            text = path.read_text() if path.exists() else ""
            for field, forms in true_forms(json.loads(train.loc[invoice.id, "extraction"])).items():
                rows.append({"ocr": name, "id": invoice.id, "capture": invoice.capture, "field": field,
                             "hit": found(field, forms, text), "has_text": bool(text)})
    scores = pd.DataFrame(rows)
    print(scores.pivot_table(index="ocr", columns="field", values="hit", aggfunc="mean").round(2))
    print(scores.pivot_table(index="ocr", columns="capture", values="hit", aggfunc="mean").round(2))
    print(scores.groupby("ocr").has_text.mean().rename("docs with text"))


if __name__ == "__main__":
    main()
