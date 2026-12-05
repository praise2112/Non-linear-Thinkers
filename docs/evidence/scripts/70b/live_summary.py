"""Live run per config: invoice seconds (median, p90), gateway calls, tokens in/out per invoice, score on the live ids."""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "explore/out/70b"
for tag in sys.argv[1:]:
    seconds, calls, tokens_in, tokens_out = [], 0, 0, 0
    invoices = sorted(path.name for path in (ROOT / f"live_{tag}").iterdir() if (path / "invoices.jsonl").exists()
                      and (path / "invoices.jsonl").read_text().strip())
    for invoice in invoices:
        seconds.append(json.loads((ROOT / f"live_{tag}" / invoice / "invoices.jsonl").read_text())["seconds"])
        for record_path in (ROOT / "cache" / f"live_{tag}" / invoice).glob("*.json"):
            record = json.loads(record_path.read_text())
            calls += 2 if record.get("format") == "json_object" else 1
            tokens_in += (record.get("usage") or {}).get("prompt", 0)
            tokens_out += (record.get("usage") or {}).get("completion", 0)
    seconds.sort()
    n = len(invoices)
    print(f"{tag}: {n} invoices, median {statistics.median(seconds):.1f}s, p90 {seconds[int(0.9 * n) - 1]:.1f}s, max {seconds[-1]:.1f}s,"
          f" {calls / n:.2f} calls/invoice, tokens in/out per invoice {tokens_in / n:.0f}/{tokens_out / n:.0f}")
