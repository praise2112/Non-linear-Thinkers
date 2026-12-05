"""Compare two Apertus caches answer by answer: same request key, same parsed answer?

Usage: python3 explore/variance/cache_diff.py <reference cache dir> <new cache dir>
Counts requests the new run shares with the reference, how many of those got a different answer (and a
different raw text), and how many requests only the new run made (they follow from an earlier changed answer).
"""
import json
import sys
from collections import Counter
from pathlib import Path


def kind(record):
    """The call's purpose, from the first line of its system prompt."""
    return record["request"]["messages"][0]["content"].splitlines()[1][:60]


reference, new = (Path(name) for name in sys.argv[1:3])
shared = changed_answer = changed_raw = only_new = 0
changed_kinds, changed_keys = Counter(), Counter()
for path in sorted(new.glob("*.json")):
    record = json.loads(path.read_text())
    old_path = reference / path.name
    if not old_path.exists():
        only_new += 1
        continue
    old = json.loads(old_path.read_text())
    shared += 1
    changed_raw += old["raw"] != record["raw"]
    if old["answer"] != record["answer"]:
        changed_answer += 1
        changed_kinds[kind(record)] += 1
        for key in (old["answer"] or {}).keys() | (record["answer"] or {}).keys():
            if (old["answer"] or {}).get(key) != (record["answer"] or {}).get(key):
                changed_keys[key] += 1
print(f"requests in the new cache: {shared + only_new}; also in the reference: {shared}; "
      f"answer changed: {changed_answer}; raw text changed: {changed_raw}; only in the new run: {only_new}")
for name, count in changed_kinds.most_common():
    print(f"  {count}  {name}")
print("answer keys changed:", ", ".join(f"{key} {count}" for key, count in changed_keys.most_common()))
