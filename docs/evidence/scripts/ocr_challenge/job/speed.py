"""Time one LightOnOCR model on a PDF folder: vLLM start and transcription measured apart.

Usage: python speed.py <model id> <pdf dir> <out dir> [--workers 32]
Appends one JSON line to <out dir>.timing.jsonl.
"""
import argparse
import json
import time
from pathlib import Path

import pymupdf

import lighton_ocr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("pdf_dir", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--workers", type=int, default=32)
    args = parser.parse_args()
    lighton_ocr.MODEL = args.model
    if "0.8B" in args.model:
        revision = lighton_ocr.SERVE_ARGS.index("--revision")
        del lighton_ocr.SERVE_ARGS[revision:revision + 2]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(args.pdf_dir.glob("*.pdf"))
    pages = sum(len(pymupdf.open(pdf)) for pdf in pdfs)
    start = time.perf_counter()
    server = lighton_ocr.start_server(args.out_dir.with_name(args.out_dir.name + ".vllm.log"))
    startup = time.perf_counter() - start
    try:
        start = time.perf_counter()
        failed = lighton_ocr.transcribe_all(pdfs, args.out_dir, f"http://127.0.0.1:{lighton_ocr.PORT}/v1", args.workers)
        seconds = time.perf_counter() - start
    finally:
        server.terminate()
        server.wait(timeout=120)
    record = {"model": args.model, "invoices": len(pdfs), "pages": pages, "failed": failed, "workers": args.workers,
              "startup_seconds": round(startup, 1), "ocr_seconds": round(seconds, 1),
              "seconds_per_page": round(seconds / pages, 3)}
    print(json.dumps(record), flush=True)
    with open(f"{args.out_dir}.timing.jsonl", "a") as timing:
        timing.write(json.dumps(record) + "\n")


if __name__ == "__main__":
    main()
