"""Count byte-identical OCR texts between the fast-batch runs, the pairs the fast_batch report quotes.

Usage, from the workspace root: python3 explore/evidence_build/text_checks.py
"""
from pathlib import Path

JOBS = Path("explore/out/fast_batch/jobs")
BENCH = JOBS / "fastbatch-075118/bench"
OVERLAP = JOBS / "fastbatch-075118/out"
VERIFY = JOBS / "fastverify-082335/out"
SUB_V23 = Path("explore/out/submissions/upload_sub-v23")

PAIRS = [
    ("PP-OCRv6 2 workers vs 4 workers", BENCH / "paddle_w4", BENCH / "paddle_w2", "*.txt"),
    ("PP-OCRv6 8 workers vs 4 workers", BENCH / "paddle_w4", BENCH / "paddle_w8", "*.txt"),
    ("PP-OCRv6 run alongside LightOnOCR vs 4 workers", BENCH / "paddle_w4", OVERLAP / "second_ocr", "*.txt"),
    ("PP-OCRv6 final script (verify job) vs 4 workers", BENCH / "paddle_w4", VERIFY / "second_ocr", "*.txt"),
    ("PP-OCRv6 recognition batch 16 vs 4 workers (batch 6)", BENCH / "paddle_w4", BENCH / "paddle_w4_rec16", "*.txt"),
    ("PP-OCRv6 4 workers vs sub-v23 texts", SUB_V23 / "second_ocr_train", BENCH / "paddle_w4", "*.txt"),
    ("LightOnOCR alone vs overlapped run", BENCH / "lighton_alone", OVERLAP / "ocr", "*.txt"),
    ("LightOnOCR alone vs verify job", BENCH / "lighton_alone", VERIFY / "ocr", "*.txt"),
    ("LightOnOCR overlapped run vs verify job", OVERLAP / "ocr", VERIFY / "ocr", "*.txt"),
    ("QR verify job vs sub-v23 QR", SUB_V23 / "qr_train", VERIFY / "qr", "*.json"),
]


def compare(reference: Path, candidate: Path, pattern: str) -> str:
    names = sorted(path.name for path in reference.glob(pattern))
    missing = [name for name in names if not (candidate / name).exists()]
    differ = [name for name in names if name not in missing
              and (reference / name).read_bytes() != (candidate / name).read_bytes()]
    same = len(names) - len(differ) - len(missing)
    return f"{same}/{len(names)} identical, {len(differ)} differ, {len(missing)} missing"


for label, reference, candidate, pattern in PAIRS:
    print(f"{label}: {compare(reference, candidate, pattern)}")
