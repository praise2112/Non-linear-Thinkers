"""Replay a set from the Apertus cache only and count Apertus calls per invoice and per kind.

Usage: python count_calls.py <pipeline worktree> <text dir> <second text dir> <qr dir> <cache dir> <out csv>
A cache miss stops the run, so it makes 0 gateway calls. One invoice runs at a time, so each
call belongs to the invoice whose decision comes next.
"""

import collections
import hashlib
import json
import os
import sys
from pathlib import Path

worktree, text_dir, second_dir, qr_dir, cache_dir, out_csv = sys.argv[1:7]
sys.path[:0] = [str(Path(worktree) / "src"), worktree]
os.chdir(worktree)
os.environ.update(LLM_NAME="apertus-v1-5-8b", LLM_BASE_URL="http://127.0.0.1:9", LLM_API_KEY="none")

from invoice_pipeline import __main__ as main_module
from invoice_pipeline import decision, extraction, totals
from invoice_pipeline.llm import REPAIR, ApertusClient

KINDS = {extraction.SYSTEM: "fields read", totals.TOTALS_SYSTEM: "totals read", decision.SYSTEM: "decision"}
current, per_invoice, characters = [], [], collections.Counter()
cached_answer, real_decide = ApertusClient.cached_answer, main_module.decide


def counted(self, messages, schema, max_tokens):
    request = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    key = hashlib.sha256(json.dumps([request, schema], sort_keys=True).encode()).hexdigest()
    if not (self.cache_dir / f"{key}.json").exists():
        sys.exit(f"cache miss {key}")
    record = cached_answer(self, messages, schema, max_tokens)
    kind = KINDS.get(messages[0]["content"], "re-ask")
    if messages[1]["content"].endswith(REPAIR):
        kind = "JSON repair retry"
    elif kind == "totals read" and len(messages) > 2:
        kind = "totals re-check"
    current.append(kind)
    characters["sent"] += sum(len(message["content"]) for message in messages)
    characters["received"] += len(record.get("raw") or "")
    return record


def decide(*args):
    result = real_decide(*args)
    per_invoice.append(list(current))
    current.clear()
    return result


ApertusClient.cached_answer = counted
main_module.decide = decide
main_module.dotenv_values = dict
sys.argv = ["invoice_pipeline", "--text-dir", text_dir, "--second-text-dir", second_dir, "--qr-dir", qr_dir,
            "--cache-dir", cache_dir, "--out", out_csv, "--workers", "1"]
main_module.main()

count = len(per_invoice)
kinds = collections.Counter(kind for calls in per_invoice for kind in calls)
print(f"invoices {count}, Apertus calls {kinds.total()}, per invoice {kinds.total() / count:.2f}, "
      "gateway calls 0 (cache only)")
for kind, calls in kinds.most_common():
    print(f"  {kind:18} {calls:4}")
print(f"re-asks on {sum('re-ask' in calls for calls in per_invoice)} invoices, "
      f"totals re-check on {sum('totals re-check' in calls for calls in per_invoice)}")
sizes = collections.Counter(len(calls) for calls in per_invoice)
print("calls per invoice: " + ", ".join(f"{size}: {n} invoices" for size, n in sorted(sizes.items())))
print(f"characters per invoice: sent {characters['sent'] / count:.0f}, received {characters['received'] / count:.0f}")
