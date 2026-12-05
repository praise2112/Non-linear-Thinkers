"""Per-invoice differences between two prediction CSVs, against the train labels: fields and decisions."""
import csv
import json
import sys


def flat(value, prefix=""):
    if isinstance(value, dict):
        out = {}
        for key, inner in value.items():
            out.update(flat(inner, f"{prefix}{key}."))
        return out
    return {prefix[:-1]: value}


def load(path):
    with open(path) as handle:
        return {row["id"]: (flat(json.loads(row["extraction"])), row["disposition"] if "disposition" in row else row[list(row)[-1]]) for row in csv.DictReader(handle)}


old, new = load(sys.argv[1]), load(sys.argv[2])
truth = load(sys.argv[3]) if len(sys.argv) > 3 else {}
changed = 0
for invoice in sorted(old.keys() & new.keys()):
    (old_fields, old_decision), (new_fields, new_decision) = old[invoice], new[invoice]
    diffs = {key: (old_fields.get(key), new_fields.get(key)) for key in old_fields.keys() | new_fields.keys()
             if str(old_fields.get(key)) != str(new_fields.get(key))}
    if diffs or old_decision != new_decision:
        changed += 1
        true_fields, true_decision = truth.get(invoice, ({}, None))
        marks = {key: f"{a!r} -> {b!r} (true {true_fields.get(key)!r})" for key, (a, b) in diffs.items()}
        print(invoice, f"decision {old_decision}->{new_decision} (true {true_decision})", json.dumps(marks, ensure_ascii=False))
print(f"{changed} of {len(old.keys() & new.keys())} invoices differ")
