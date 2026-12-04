"""Create a deterministic, leakage-screened validation manifest from labeled train data."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path


def compact(value: object) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def read_paid_keys(database: Path) -> tuple[dict[str, int], set[tuple[int, str]]]:
    uri = f"{database.resolve().as_uri()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.execute("PRAGMA query_only = ON")
        vendors = {
            compact(uid): int(vendor_key)
            for uid, vendor_key in connection.execute("SELECT uid, vendor_key FROM vendors")
            if compact(uid)
        }
        paid = {
            (int(vendor_key), compact(invoice_number))
            for vendor_key, invoice_number in connection.execute(
                "SELECT vendor_key, invoice_number FROM paid_invoices"
            )
        }
    return vendors, paid


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-csv", type=Path, required=True)
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--pdf-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--count", type=int, default=80)
    args = parser.parse_args()
    if args.count < 2:
        parser.error("--count must be at least 2 to include both dispositions")

    vendors, paid = read_paid_keys(args.records)
    with args.train_csv.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"id", "extraction", "disposition"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            parser.error("Training CSV must have id, extraction, and disposition columns")
        rows = list(reader)

    eligible: dict[str, list[dict[str, str]]] = {"pay": [], "not_pay": []}
    exclusions = Counter()
    ids_seen = set()
    for row in rows:
        invoice_id = row["id"]
        if invoice_id in ids_seen:
            parser.error("Training CSV contains duplicate invoice IDs")
        ids_seen.add(invoice_id)
        try:
            extraction = json.loads(row["extraction"])
        except (TypeError, ValueError):
            exclusions["invalid_extraction_json"] += 1
            continue
        issuer = extraction.get("issuer") or {}
        uid_key = compact(issuer.get("uid"))
        number_key = compact(extraction.get("number"))
        if not uid_key or not number_key:
            exclusions["missing_uid_or_invoice_number"] += 1
            continue
        vendor_key = vendors.get(uid_key)
        if vendor_key is not None and (vendor_key, number_key) in paid:
            exclusions["exact_uid_and_invoice_number_in_paid_history"] += 1
            continue
        disposition = row["disposition"]
        if disposition not in eligible:
            exclusions["unexpected_disposition"] += 1
            continue
        eligible[disposition].append(row)

    if args.count > sum(map(len, eligible.values())):
        parser.error("Requested manifest is larger than the leakage-screened eligible set")
    if not all(eligible.values()):
        parser.error("Both dispositions must have leakage-screened eligible examples")

    exact = {label: args.count * len(group) / sum(map(len, eligible.values()))
             for label, group in eligible.items()}
    allocations = {label: int(value) for label, value in exact.items()}
    remainder = args.count - sum(allocations.values())
    for label in sorted(exact, key=lambda item: exact[item] - allocations[item], reverse=True)[:remainder]:
        allocations[label] += 1

    chosen = []
    for label, group in eligible.items():
        ranked = sorted(
            group,
            key=lambda row: hashlib.sha256(
                f"apertus-memory-validation-v1:{row['id']}".encode("utf-8")
            ).hexdigest(),
        )
        chosen.extend(ranked[:allocations[label]])
    chosen.sort(key=lambda row: row["id"])

    missing_pdfs = [row["id"] for row in chosen if not (args.pdf_dir / f"{row['id']}.pdf").is_file()]
    if missing_pdfs:
        parser.error(f"{len(missing_pdfs)} selected validation PDFs are missing")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["id", "disposition"])
        writer.writeheader()
        writer.writerows({"id": row["id"], "disposition": row["disposition"]} for row in chosen)
    summary = {
        "manifest": str(args.out),
        "selected_count": len(chosen),
        "selected_dispositions": dict(Counter(row["disposition"] for row in chosen)),
        "training_rows": len(rows),
        "eligible_by_disposition": {label: len(group) for label, group in eligible.items()},
        "excluded_rows": dict(exclusions),
        "leakage_rule": "Exclude rows whose exact normalized UID and invoice number occur together in paid_invoices.",
        "selection_rule": "Stratified by disposition; lowest SHA-256 rank for fixed seed string apertus-memory-validation-v1.",
    }
    args.out.with_suffix(".json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
