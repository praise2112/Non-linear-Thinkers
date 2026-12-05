"""PP-OCRv6 medium on GPU: <id>.txt (reading order, as the repo's second OCR) plus <id>.json with boxes.

Usage: python paddle_boxes.py <pdf dir> <out dir> [--workers 4]
"""
import argparse
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pymupdf

ocr = None


def load_model():
    global ocr
    from paddleocr import PaddleOCR

    ocr = PaddleOCR(text_detection_model_name="PP-OCRv6_medium_det", text_recognition_model_name="PP-OCRv6_medium_rec",
                    use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False,
                    device="gpu")


def reading_order(lines):
    lines = sorted(lines, key=lambda line: line["box"][1])
    rows = []
    for line in lines:
        _, y0, _, y1 = line["box"]
        centre = (y0 + y1) / 2
        if rows:
            first = rows[-1][0]["box"]
            if abs(centre - (first[1] + first[3]) / 2) < (first[3] - first[1]) / 2:
                rows[-1].append(line)
                continue
        rows.append([line])
    return [line for row in rows for line in sorted(row, key=lambda line: line["box"][0])]


def transcribe(job):
    pdf_path, out_dir = job
    pages = []
    for page in pymupdf.open(pdf_path):
        pixmap = page.get_pixmap(dpi=200)
        image = np.frombuffer(pixmap.samples, np.uint8).reshape(pixmap.height, pixmap.width, pixmap.n)
        result = ocr.predict(np.ascontiguousarray(image[:, :, 2::-1]))[0]
        lines = [{"text": text, "score": round(float(score), 4), "box": [int(v) for v in box]}
                 for text, score, box in zip(result["rec_texts"], result["rec_scores"], result["rec_boxes"])]
        pages.append(reading_order(lines))
    (out_dir / f"{pdf_path.stem}.json").write_text(json.dumps({"pages": pages}))
    (out_dir / f"{pdf_path.stem}.txt").write_text("\n\n".join("\n".join(l["text"] for l in p) for p in pages) + "\n")
    return len(pages)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf_dir", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(pdf, args.out_dir) for pdf in sorted(args.pdf_dir.glob("*.pdf"))]
    with Pool(args.workers, initializer=load_model) as pool:
        pool.map(transcribe, jobs[:args.workers])  # warm-up: model load and first predict
        start = time.perf_counter()
        pages = sum(pool.map(transcribe, jobs))
        seconds = time.perf_counter() - start
    record = {"model": "PP-OCRv6_medium", "invoices": len(jobs), "pages": pages, "workers": args.workers,
              "ocr_seconds": round(seconds, 1), "seconds_per_page": round(seconds / pages, 3)}
    print(json.dumps(record), flush=True)
    with open(f"{args.out_dir}.timing.jsonl", "a") as timing:
        timing.write(json.dumps(record) + "\n")


if __name__ == "__main__":
    main()
