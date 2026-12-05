"""Count how a prediction CSV differs from a reference CSV: invoices, fields and decisions changed.

Usage: python3 explore/variance/compare.py <reference csv> <prediction csv> [--show-ids]
Prints counts only, plus the ids of changed invoices with --show-ids.
"""
import csv
import json
import sys
from collections import Counter


def flatten(value, prefix=""):
    if isinstance(value, dict):
        return {key: leaf for name, child in value.items() for key, leaf in flatten(child, f"{prefix}{name}.").items()}
    return {prefix.rstrip("."): value}


def load(path):
    with open(path) as file:
        return {row["id"]: row for row in csv.DictReader(file)}


reference, prediction = load(sys.argv[1]), load(sys.argv[2])
assert reference.keys() == prediction.keys(), "the two CSVs hold different invoices"
field_changes, spacing_only, changed_ids, decision_ids = Counter(), Counter(), set(), set()
for invoice_id, row in reference.items():
    old, new = flatten(json.loads(row["extraction"])), flatten(json.loads(prediction[invoice_id]["extraction"]))
    for field in old.keys() | new.keys():
        if old.get(field) == new.get(field):
            continue
        field_changes[field] += 1
        changed_ids.add(invoice_id)
        if isinstance(old.get(field), str) and isinstance(new.get(field), str) and \
                old[field].replace(" ", "") == new[field].replace(" ", ""):
            spacing_only[field] += 1
    if row["disposition"] != prediction[invoice_id]["disposition"]:
        decision_ids.add(invoice_id)

print(f"invoices: {len(reference)}, with any field changed: {len(changed_ids)}, decisions changed: {len(decision_ids)}")
print(f"field values changed: {sum(field_changes.values())}"
      f" ({sum(spacing_only.values())} differ only in spaces)")
for field, count in field_changes.most_common():
    print(f"  {field}: {count}" + (f" ({spacing_only[field]} spaces only)" if spacing_only[field] else ""))
if "--show-ids" in sys.argv:
    print("changed ids:", " ".join(sorted(changed_ids)) or "none")
    print("decision ids:", " ".join(sorted(decision_ids)) or "none")
