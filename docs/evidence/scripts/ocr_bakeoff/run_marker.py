"""Convert invoice PDFs to markdown with Marker, --workers invoices in parallel.

Usage: envs/marker/bin/python run_marker.py fast|balanced|vllm <output dir> [--pdf-dir DIR] [--workers 2] [--force-ocr]
Without --pdf-dir it reads the bake-off sample ids from data/train. fast is CPU only (Indra OCR);
balanced and vllm call Surya 2.5 through one server the parent spawns (same env vars as run_surya.py).
Without --force-ocr, digital PDFs use their text layer. Writes <output dir>/<id>.txt and
<output dir>.stats.jsonl (one line per page, the invoice's time split evenly). Ids whose .txt exists are skipped.
"""
import argparse
import csv
import json
import multiprocessing
import os
import time
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]

converter = None


def load_model(mode, force_ocr):
    global converter
    from marker.converters.pdf import PdfConverter
    from marker.models import create_model_dict

    config = {"mode": mode, "force_ocr": force_ocr, "extract_images": False,
              "keep_pageheader_in_output": True, "keep_pagefooter_in_output": True}
    converter = PdfConverter(artifact_dict=create_model_dict(load_indra=mode != "vllm"), config=config)


def convert_invoice(pdf_path):
    start = time.perf_counter()
    markdown = converter(str(pdf_path)).markdown
    return pdf_path.stem, markdown, len(pymupdf.open(pdf_path)), time.perf_counter() - start


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["fast", "balanced", "vllm"])
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--force-ocr", action="store_true")
    args = parser.parse_args()
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.pdf_dir:
        pdfs = sorted(args.pdf_dir.glob("*.pdf"))
    else:
        with (ROOT / "explore/out/ocr_bakeoff_sample.csv").open() as sample:
            pdfs = [ROOT / f"data/train/{row['id']}.pdf" for row in csv.DictReader(sample)]
    todo = [pdf for pdf in pdfs if not (out_dir / f"{pdf.stem}.txt").exists()]
    print(f"{len(todo)} of {len(pdfs)} invoices to do", flush=True)
    if not todo:
        return

    manager = None
    if args.mode != "fast":
        from surya import SuryaInferenceManager

        manager = SuryaInferenceManager()
        manager.start()
        # Spawned workers attach to this server instead of each starting their own.
        os.environ["SURYA_INFERENCE_URL"] = manager.backend.handle.base_url
    pages = 0
    try:
        start = time.perf_counter()
        context = multiprocessing.get_context("spawn")
        with context.Pool(args.workers, initializer=load_model, initargs=(args.mode, args.force_ocr)) as pool, \
                Path(f"{out_dir.parent / out_dir.name}.stats.jsonl").open("a") as stats:
            for invoice_id, markdown, page_count, seconds in pool.imap_unordered(convert_invoice, todo):
                for number in range(1, page_count + 1):
                    stats.write(json.dumps({"id": invoice_id, "page": number,
                                            "seconds": round(seconds / page_count, 2)}) + "\n")
                (out_dir / f"{invoice_id}.txt").write_text(markdown)
                pages += page_count
                print(invoice_id, page_count, f"{seconds:.1f} s", flush=True)
            wall = time.perf_counter() - start
            stats.write(json.dumps({"invoices": len(todo), "pages": pages, "wall_seconds": round(wall, 1),
                                    "seconds_per_page": round(wall / max(pages, 1), 2)}) + "\n")
    finally:
        if manager:
            manager.stop()
    print(f"{len(todo)} invoices, {pages} pages in {wall:.1f} s")


if __name__ == "__main__":
    main()
