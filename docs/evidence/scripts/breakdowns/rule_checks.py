"""Run the record checks on train's true extractions; write explore/out/rule_flags.csv."""
import json
import re
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CHECKS = [
    "uid_missing", "uid_unknown", "number_missing", "total_missing", "iban_missing",
    "already_paid", "blacklisted", "iban_mismatch", "iban_checksum",
]


def compact(text):
    return re.sub(r"\s", "", text or "").upper()


def bare_uid(uid):
    return compact(re.sub(r"\s*(MWST|TVA|IVA|VAT)\.?$", "", uid or "", flags=re.I))


def iban_valid(iban):
    rotated = iban[4:] + iban[:4]
    return int("".join(str(int(char, 36)) for char in rotated)) % 97 == 1


def main():
    train = pd.read_csv(ROOT / "data/train.csv")
    con = sqlite3.connect(ROOT / "data/elsinore.sqlite")
    vendors = pd.read_sql("select * from vendors", con)
    blacklist = pd.read_sql("select * from blacklist", con)
    paid = pd.read_sql("select * from paid_invoices", con)

    vendor_by_uid = {compact(r["uid"]): r for r in vendors.to_dict("records")}
    blacklist_by = {
        "uid": {compact(r["uid"]): r["reason"] for r in blacklist.to_dict("records")},
        "iban": {compact(r["iban"]): r["reason"] for r in blacklist.to_dict("records")},
        "name": {r["name"].strip().lower(): r["reason"] for r in blacklist.to_dict("records")},
    }
    paid_keys = set(zip(paid.vendor_key, paid.invoice_number))

    rows = []
    for invoice_id, raw, disposition in train[["id", "extraction", "disposition"]].itertuples(index=False):
        extraction = json.loads(raw)
        uid = bare_uid(extraction["issuer"].get("uid"))
        iban = compact(extraction["payment"].get("iban"))
        name = (extraction["issuer"].get("name") or "").strip().lower()
        vendor = vendor_by_uid.get(uid)
        blacklist_hits = [
            f"{field}: {table[key]}"
            for field, key in (("uid", uid), ("iban", iban), ("name", name))
            if key and (table := blacklist_by[field]).get(key)
        ]
        flags = {
            "uid_missing": not uid,
            "uid_unknown": bool(uid) and vendor is None,
            "number_missing": extraction.get("number") is None,
            "total_missing": extraction.get("total") is None,
            "iban_missing": not iban,
            "already_paid": vendor is not None and (vendor["vendor_key"], extraction.get("number")) in paid_keys,
            "blacklisted": bool(blacklist_hits),
            "iban_mismatch": bool(iban and vendor and vendor["iban"] and iban != compact(vendor["iban"])),
            "iban_checksum": bool(iban) and not iban_valid(iban),
        }
        rows.append({"id": invoice_id, "disposition": disposition,
                     "vendor_key": vendor["vendor_key"] if vendor else None,
                     "blacklist_hits": "; ".join(blacklist_hits), **flags})

    flags = pd.DataFrame(rows)
    flags["explained"] = flags[CHECKS].any(axis=1)
    out = ROOT / "explore/out/rule_flags.csv"
    flags.to_csv(out, index=False)
    print(flags.groupby("disposition")[CHECKS].sum().T)
    print(pd.crosstab(flags.disposition, flags.explained))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
