"""Count invoices whose extraction or decision differs exactly between two prediction CSVs; prints ids only with --ids.

Usage: python3 explore/datefix/count_changes.py <old csv> <new csv> [--ids]
"""
import csv
import json
import sys

old = {row["id"]: row for row in csv.DictReader(open(sys.argv[1]))}
new = {row["id"]: row for row in csv.DictReader(open(sys.argv[2]))}
assert old.keys() == new.keys(), "different invoice ids"
fields = [i for i in old if json.loads(old[i]["extraction"]) != json.loads(new[i]["extraction"])]
decisions = [i for i in old if old[i]["disposition"] != new[i]["disposition"]]
print(f"invoices {len(old)}, with any field changed {len(fields)}, decisions changed {len(decisions)}")
if "--ids" in sys.argv:
    print("fields:", fields, "decisions:", decisions)
