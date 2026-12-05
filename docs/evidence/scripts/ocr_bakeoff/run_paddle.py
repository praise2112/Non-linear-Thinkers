"""OCR invoice PDFs with classic PaddleOCR (PP-OCR) on CPU, --workers invoices in parallel.

Usage: CUDA_VISIBLE_DEVICES= envs/paddle/bin/python run_paddle.py mobile|server|v6 <output dir>
       [--pdf-dir DIR] [--workers 2] [--threads 4]
Without --pdf-dir it reads the bake-off sample ids from data/train. Writes <output dir>/<id>.txt
(pages split by a blank line), <id>.json (per-line text, score, box) and <output dir>.stats.jsonl
(one line per page). Ids whose .txt exists are skipped, so reruns resume.
"""
import argparse
import csv
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pymupdf

ROOT = Path(__file__).resolve().parents[2]
MODELS = {
    "mobile": ("PP-OCRv5_mobile_det", "latin_PP-OCRv5_mobile_rec"),
    "server": ("PP-OCRv5_server_det", "PP-OCRv5_server_rec"),
    "v6": ("PP-OCRv6_medium_det", "PP-OCRv6_medium_rec"),
}

ocr = None


def load_model(config, threads):
    global ocr
    from paddleocr import PaddleOCR

    det, rec = MODELS[config]
    ocr = PaddleOCR(
        text_detection_model_name=det,
        text_recognition_model_name=rec,
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
        cpu_threads=threads,
    )


def reading_order(lines):
    """Top-to-bottom rows, left-to-right inside a row; a row holds boxes whose centre
    sits within half a line height of the row's first box."""
    lines = sorted(lines, key=lambda line: line["box"][1])
    rows = []
    for line in lines:
        x0, y0, x1, y1 = line["box"]
        centre = (y0 + y1) / 2
        if rows:
            first = rows[-1][0]["box"]
            if abs(centre - (first[1] + first[3]) / 2) < (first[3] - first[1]) / 2:
                rows[-1].append(line)
                continue
        rows.append([line])
    return [line for row in rows for line in sorted(row, key=lambda line: line["box"][0])]


def ocr_invoice(args):
    pdf_path, out_dir = args
    invoice_id = pdf_path.stem
    pages, seconds = [], []
    for page in pymupdf.open(pdf_path):
        pixmap = page.get_pixmap(dpi=200)
        image = np.frombuffer(pixmap.samples, np.uint8).reshape(pixmap.height, pixmap.width, pixmap.n)
        bgr = np.ascontiguousarray(image[:, :, 2::-1])
        start = time.perf_counter()
        result = ocr.predict(bgr)[0]
        seconds.append(round(time.perf_counter() - start, 2))
        lines = [
            {"text": text, "score": round(float(score), 4), "box": [int(v) for v in box]}
            for text, score, box in zip(result["rec_texts"], result["rec_scores"], result["rec_boxes"])
        ]
        pages.append(reading_order(lines))
    text = "\n\n".join("\n".join(line["text"] for line in page) for page in pages)
    (out_dir / f"{invoice_id}.json").write_text(json.dumps({"seconds": seconds, "pages": pages}))
    (out_dir / f"{invoice_id}.txt").write_text(text + "\n")
    return invoice_id, seconds


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", choices=list(MODELS))
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    os.environ["OMP_NUM_THREADS"] = str(args.threads)
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.pdf_dir:
        pdfs = sorted(args.pdf_dir.glob("*.pdf"))
    else:
        with (ROOT / "explore/out/ocr_bakeoff_sample.csv").open() as sample:
            pdfs = [ROOT / f"data/train/{row['id']}.pdf" for row in csv.DictReader(sample)]
    todo = [(pdf, out_dir) for pdf in pdfs if not (out_dir / f"{pdf.stem}.txt").exists()]
    print(f"{args.config}: {len(todo)} of {len(pdfs)} to do, {args.workers} workers x {args.threads} threads", flush=True)
    if not todo:
        return
    pages = 0
    start = time.perf_counter()
    with Pool(args.workers, initializer=load_model, initargs=(args.config, args.threads)) as pool, \
            Path(f"{out_dir.parent / out_dir.name}.stats.jsonl").open("a") as stats:
        for invoice_id, seconds in pool.imap_unordered(ocr_invoice, todo):
            for number, page_seconds in enumerate(seconds, 1):
                stats.write(json.dumps({"id": invoice_id, "page": number, "seconds": page_seconds}) + "\n")
            pages += len(seconds)
            print(invoice_id, seconds, flush=True)
        wall = time.perf_counter() - start
        stats.write(json.dumps({"invoices": len(todo), "pages": pages, "wall_seconds": round(wall, 1),
                                "seconds_per_page": round(wall / max(pages, 1), 2)}) + "\n")
    print(f"{len(todo)} invoices, {pages} pages in {wall:.1f} s", flush=True)


if __name__ == "__main__":
    main()
