"""Load PP-OCRv6 once, then OCR one PDF per stdin line "<pdf>\t<out dir>" and answer its seconds on stdout.

Usage: paddle_worker.py <cpu|gpu>; library output goes to stderr, so stdout carries only the answers.
"""

import os
import sys
import time
from pathlib import Path

answers = os.fdopen(os.dup(1), "w")
os.dup2(2, 1)
os.environ["OMP_NUM_THREADS"] = "4"
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

from invoice_pipeline import second_ocr  # noqa: E402

started = time.perf_counter()
second_ocr.load_model(sys.argv[1], 4)
print(f"ready after {time.perf_counter() - started:.1f}s", file=answers, flush=True)
for line in sys.stdin:
    pdf, out_dir = line.rstrip("\n").split("\t")
    started = time.perf_counter()
    second_ocr.transcribe_invoice((Path(pdf), Path(out_dir)))
    print(f"{time.perf_counter() - started:.3f}", file=answers, flush=True)
