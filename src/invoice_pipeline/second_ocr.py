"""OCR invoice PDFs into one <id>.txt per invoice with PP-OCRv6, on CPU or GPU (`make second-ocr`).

Invoices with an <id>.txt are skipped, so reruns resume.
"""

import argparse
import json
import os
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pymupdf

from .ocr import write_text_atomically

DETECTION_MODEL = "PP-OCRv6_medium_det"
RECOGNITION_MODEL = "PP-OCRv6_medium_rec"

ocr = None


def main():
    parser = argparse.ArgumentParser(description="OCR invoice PDFs to <id>.txt with PP-OCRv6.")
    parser.add_argument("--pdf-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2, help="invoices in parallel")
    parser.add_argument("--threads", type=int, default=4, help="CPU threads per worker")
    parser.add_argument("--device", choices=["cpu", "gpu"], default="cpu", help="gpu needs paddlepaddle-gpu")
    args = parser.parse_args()
    os.environ["OMP_NUM_THREADS"] = str(args.threads)
    # PaddleX otherwise probes every model host on startup, which can hang offline.
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    todo = [p for p in sorted(args.pdf_dir.glob("*.pdf"))
            if not all((args.out_dir / (p.stem + ext)).exists() for ext in (".txt", ".spelling.json"))]
    print(f"{len(todo)} invoices to OCR into {args.out_dir}", flush=True)
    if not todo:
        return
    jobs = [(pdf, args.out_dir) for pdf in todo]
    with Pool(args.workers, initializer=load_model, initargs=(args.device, args.threads)) as pool:
        for done, invoice_id in enumerate(pool.imap_unordered(transcribe_invoice, jobs), 1):
            print(f"{done}/{len(todo)} {invoice_id}", flush=True)
        pool.close()
        pool.join()


def load_model(device: str, threads: int):
    global ocr
    from paddleocr import PaddleOCR

    ocr = PaddleOCR(
        text_detection_model_name=DETECTION_MODEL,
        text_recognition_model_name=RECOGNITION_MODEL,
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device=device,
        cpu_threads=threads,
    )


def transcribe_invoice(job: tuple[Path, Path]) -> str:
    pdf_path, out_dir = job
    pages, sources = [], []
    with pymupdf.open(pdf_path) as doc:
        for page in doc:
            native = page.get_text(sort=True).strip()
            if usable_text(native):
                pages.append(native)
                sources.append("pdf_text")
                continue
            pixmap = page.get_pixmap(dpi=200)
            image = np.frombuffer(pixmap.samples, np.uint8).reshape(pixmap.height, pixmap.width, pixmap.n)
            bgr = np.ascontiguousarray(image[:, :, 2::-1])
            result = ocr.predict(bgr)[0]
            lines = [{"text": text, "box": [int(v) for v in box]}
                     for text, box in zip(result["rec_texts"], result["rec_boxes"])]
            pages.append("\n".join(line["text"] for line in reading_order(lines)))
            sources.append("pp_ocr")
    write_text_atomically(out_dir / f"{pdf_path.stem}.txt", "\n\n".join(pages) + "\n")
    write_text_atomically(out_dir / f"{pdf_path.stem}.spelling.json", json.dumps(sources))
    return pdf_path.stem


def usable_text(text: str) -> bool:
    """Reject sparse overlays and corrupt text layers on scanned pages."""
    return (len(text.split()) >= 8 and sum(c.isalnum() for c in text) >= 40
            and "\ufffd" not in text and all(c.isprintable() or c.isspace() for c in text))


def reading_order(lines: list[dict]) -> list[dict]:
    """Top-to-bottom rows, left-to-right inside a row; a row holds boxes whose centre
    sits within half a line height of the row's first box."""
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


if __name__ == "__main__":
    main()
