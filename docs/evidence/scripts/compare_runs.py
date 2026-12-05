"""Per-invoice decision and field changes between two prediction CSVs, judged against train truth.

Usage: python3 explore/compare_runs.py <old csv> <new csv>
"""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
truth = {r["id"]: r for r in csv.DictReader(open(ROOT / "data/train.csv"))}


def flat(e):
    address = e["issuer"]["address"] or {}
    return {"number": e["number"], "issued_on": e["issued_on"], "due_on": e["due_on"], "currency": e["currency"],
            "name": e["issuer"]["name"], "uid": e["issuer"]["uid"], "subtotal": e["subtotal"], "total": e["total"],
            "iban": e["payment"]["iban"], "reference": e["payment"]["reference"],
            **{"address_" + k: v for k, v in address.items()}}


def norm(v):
    return re.sub(r"\s", "", str(v)).lower() if v is not None else None


old = {r["id"]: r for r in csv.DictReader(open(sys.argv[1]))}
new = {r["id"]: r for r in csv.DictReader(open(sys.argv[2]))}
for i in sorted(set(old) & set(new)):
    t = truth.get(i)
    if old[i]["disposition"] != new[i]["disposition"]:
        verdict = "" if not t else ("RIGHT" if new[i]["disposition"] == t["disposition"] else "WRONG")
        print(f"decision {i}: {old[i]['disposition']} -> {new[i]['disposition']} {verdict}")
    a, b = flat(json.loads(old[i]["extraction"])), flat(json.loads(new[i]["extraction"]))
    ft = flat(json.loads(t["extraction"])) if t else {}
    for k in a:
        if norm(a[k]) != norm(b[k]):
            verdict = "" if not t else ("FIXED" if norm(b[k]) == norm(ft[k]) else "BROKE" if norm(a[k]) == norm(ft[k]) else "still wrong")
            print(f"  field {i} {k}: {a[k]!r} -> {b[k]!r} {verdict}")
