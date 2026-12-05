"""Latency and throughput from one spec job's out/ folder.

Usage: uv run python explore/spec/summarize.py <job out dir>
"""
import re
import statistics
import sys
from pathlib import Path


def p90(values):
    return statistics.quantiles(values, n=10, method="inclusive")[-1]


def latency(log: Path) -> str:
    text = log.read_text()
    invoices = [float(s) for s in re.findall(r"invoice_seconds=([\d.]+)", text)]
    pages = [(int(t), float(s)) for t, s in re.findall(r"tokens=(\d+) page_seconds=([\d.]+)", text)]
    per_page = [float(s) / int(n) for n, s in re.findall(r"pages=(\d+) invoice_seconds=([\d.]+)", text)]
    page_seconds = [s for _, s in pages]
    tokens_per_second = sum(t for t, _ in pages) / sum(page_seconds)
    return (f"{log.stem}: {len(invoices)} invoices, invoice s median {statistics.median(invoices):.2f} "
            f"p90 {p90(invoices):.2f}; page request s median {statistics.median(page_seconds):.2f} "
            f"p90 {p90(page_seconds):.2f}; invoice s / pages median {statistics.median(per_page):.2f} "
            f"p90 {p90(per_page):.2f}; {tokens_per_second:.0f} tokens/s per page request")


def acceptance(vllm_log: Path) -> str:
    pattern = r"Mean acceptance length: ([\d.]+).*?Accepted: (\d+) tokens, Drafted: (\d+) tokens"
    lines = [(float(m), int(a), int(d)) for m, a, d in re.findall(pattern, vllm_log.read_text(errors="replace"))]
    accepted = sum(a for _, a, _ in lines)
    drafted = sum(d for _, _, d in lines)
    steps = sum(a / (m - 1) for m, a, _ in lines if m > 1)
    if not drafted:
        return f"{vllm_log.stem}: no speculation metrics"
    return (f"{vllm_log.stem}: mean acceptance length {1 + accepted / steps:.2f} tokens per step, "
            f"{accepted / drafted:.0%} of {drafted} drafted tokens accepted")


def main():
    out = Path(sys.argv[1])
    print((out / "timings.txt").read_text())
    for tag in ("base", "spec"):
        if (out / f"{tag}_latency.log").exists():
            print(latency(out / f"{tag}_latency.log"))
    for log in sorted(out.glob("spec*.vllm.log")):
        print(acceptance(log))
    timings = dict(re.findall(r"(\w+)=(\S+)", (out / "timings.txt").read_text()))
    if "spec400_seconds" in timings:
        done = len(list((out / "spec400").glob("*.txt")))
        pages = sum(map(int, re.findall(r"pages=(\d+) invoice_seconds", (out / "spec400.log").read_text())))
        print(f"spec400: {done} texts, {pages} pages, {int(timings['spec400_seconds']) / pages:.3f} s/page after ready")


if __name__ == "__main__":
    main()
