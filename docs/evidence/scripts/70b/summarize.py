"""Calls per invoice by kind, tokens and gateway seconds per call, from a run's cache and call log."""
import collections
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for tag in sys.argv[1:]:
    out = ROOT / "explore/out/70b" / tag
    calls = [json.loads(line) for line in (out / "calls.jsonl").open()]
    invoices = sum(1 for _ in (out / "invoices.jsonl").open())
    kinds = collections.Counter(call["kind"] for call in calls)
    records = {}
    for call in calls:
        records.setdefault(call["key"], call["kind"])
    timed = []
    for key, kind in records.items():
        record = json.loads((ROOT / "explore/out/70b/cache" / tag / f"{key}.json").read_text())
        if record.get("usage"):
            timed.append((kind, record["seconds"], record["usage"]["prompt"], record["usage"]["completion"]))
    total_calls = sum(2 if call["format"] == "json_object" else 1 for call in calls)
    line = f"{tag}: {invoices} invoices, {total_calls / invoices:.2f} calls/invoice " + json.dumps({k: round(v / invoices, 2) for k, v in kinds.items()})
    if timed:
        line += f"; fresh calls {len(timed)}, tokens in/out per invoice {sum(t[2] for t in timed) / invoices:.0f}/{sum(t[3] for t in timed) / invoices:.0f}"
        for kind in sorted({t[0] for t in timed}):
            seconds = [t[1] for t in timed if t[0] == kind]
            line += f"; {kind} median {statistics.median(seconds):.1f}s (n={len(seconds)})"
    print(line)
