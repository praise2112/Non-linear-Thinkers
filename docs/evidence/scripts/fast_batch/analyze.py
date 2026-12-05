"""Summarize a fast-batch bench job: phase times, GPU memory peaks, and which texts differ between runs.

Usage: uv run python explore/fast_batch/analyze.py <downloaded jobs/<name> dir>
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REFERENCE_SECOND = ROOT / "explore/out/submissions/upload_sub-v23/second_ocr_train"
REFERENCE_LIGHTON = ROOT / "explore/out/fastocr/best400"

job = Path(sys.argv[1])
bench, out = job / "bench", job / "out"


def differing(a: Path, b: Path) -> str:
    if not a.is_dir() or not b.is_dir():
        return "missing"
    names = sorted(p.name for p in a.glob("*.txt"))
    missing = [n for n in names if not (b / n).exists()]
    differ = [n for n in names if (b / n).exists() and (a / n).read_bytes() != (b / n).read_bytes()]
    return f"{len(names) - len(differ) - len(missing)}/{len(names)} identical, {len(differ)} differ, {len(missing)} missing"


print("== timings (epoch, seconds since start, event)")
print((bench / "timings.txt").read_text())
if (out / "timings.txt").exists():
    print("== overlapped ocr_hf_job.sh timings")
    print((out / "timings.txt").read_text())

marks = []
for line in (bench / "timings.txt").read_text().splitlines():
    epoch, _, event = line.split(" ", 2)
    marks.append((int(epoch), event))
smi = []
for line in (bench / "smi.txt").read_text().splitlines():
    parts = line.replace(",", " ").split()
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        smi.append(tuple(map(int, parts)))
print("== GPU memory and utilization per phase (MiB peak, mean util %)")
for (start, event), (end, _) in zip(marks, marks[1:]):
    window = [(m, u) for t, m, u in smi if start <= t < end]
    if window:
        print(f"{event[:60]:60s} {end - start:5d}s peak {max(m for m, _ in window):6d} MiB "
              f"util {sum(u for _, u in window) / len(window):5.1f}%")

print("== PP-OCRv6 texts")
w4 = bench / "paddle_w4"
print("w4 vs sub-v23 reference:", differing(REFERENCE_SECOND, w4))
for tag in ("w2", "w8", "w4_rec16"):
    print(f"{tag} vs w4:", differing(w4, bench / f"paddle_{tag}"))
print("overlapped vs w4:", differing(w4, out / "second_ocr"))
print("== LightOnOCR texts")
print("overlapped vs alone:", differing(bench / "lighton_alone", out / "ocr"))
print("alone vs best400:", differing(REFERENCE_LIGHTON, bench / "lighton_alone"))
print("overlapped vs best400:", differing(REFERENCE_LIGHTON, out / "ocr"))
print("bi_run1 vs bi_run2:", differing(bench / "bi_run1", bench / "bi_run2"))
print("== QR")
qr = sorted((out / "qr").glob("*.json")) if (out / "qr").is_dir() else []
reference_qr = ROOT / "explore/out/submissions/upload_sub-v23/qr_train"
same = sum((reference_qr / p.name).exists() and (reference_qr / p.name).read_bytes() == p.read_bytes() for p in qr)
print(f"qr: {len(qr)} files, {same} identical to sub-v23 qr_train")
