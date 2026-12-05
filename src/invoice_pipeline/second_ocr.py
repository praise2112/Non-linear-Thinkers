"""OCR invoice PDFs into one <id>.txt per invoice with PP-OCRv6, on CPU or GPU (`make second-ocr`).

A page with a usable text layer takes that text instead of the OCR.

Invoices with an <id>.txt are skipped, so reruns resume. With --serve the model stays loaded:
each PDF path read on stdin is written to <out-dir>/<id>.txt, with the OCR'd pages' line boxes in
<id>.boxes.json, then the text path is printed.
"""

import argparse
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pymupdf

from .ocr import pending_pdfs, write_text_atomically

DETECTION_MODEL = "PP-OCRv6_medium_det"
RECOGNITION_MODEL = "PP-OCRv6_medium_rec"

ocr = None


def main():
    parser = argparse.ArgumentParser(description="OCR invoice PDFs to <id>.txt with PP-OCRv6.")
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2, help="invoices in parallel")
    parser.add_argument("--threads", type=int, default=4, help="CPU threads per worker")
    parser.add_argument("--device", choices=["cpu", "gpu"], default="cpu", help="gpu needs paddlepaddle-gpu")
    parser.add_argument("--serve", action="store_true", help="keep the model loaded and take PDF paths on stdin")
    args = parser.parse_args()
    os.environ["OMP_NUM_THREADS"] = str(args.threads)
    # PaddleX otherwise probes every model host on startup, which can hang offline.
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.serve:
        serve(args.out_dir, args.device, args.threads)
        return
    if args.pdf_dir is None:
        parser.error("--pdf-dir is required unless --serve")
    todo = pending_pdfs(args.pdf_dir, args.out_dir)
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


def serve(out_dir: Path, device: str, threads: int):
    """A failed PDF prints its path, a tab and the error, and the loop goes on."""
    load_model(device, threads)
    print("ready", flush=True)
    for line in sys.stdin:
        pdf_path = Path(line.strip())
        out_path = out_dir / f"{pdf_path.stem}.txt"
        try:
            pages = invoice_pages(pdf_path)
            write_text_atomically(out_path.with_suffix(".boxes.json"), json.dumps([page["boxes"] for page in pages]))
            write_text_atomically(out_path, joined_text(pages))
        except Exception as error:  # noqa: BLE001
            print(f"{out_path}\t{error!r}", flush=True)
            continue
        print(out_path, flush=True)


def transcribe_invoice(job: tuple[Path, Path]) -> str:
    pdf_path, out_dir = job
    write_text_atomically(out_dir / f"{pdf_path.stem}.txt", invoice_text(pdf_path))
    return pdf_path.stem


def invoice_text(pdf_path: Path) -> str:
    return joined_text(invoice_pages(pdf_path))


def joined_text(pages: list[dict]) -> str:
    return "\n\n".join(page["text"] for page in pages) + "\n"


def invoice_pages(pdf_path: Path) -> list[dict]:
    """Each page's text; an OCR'd page also has its line boxes as fractions of the page, a text-layer page None."""
    pages = []
    for page in pymupdf.open(pdf_path):
        native = page.get_text(sort=True).strip()
        if usable_text(native):
            pages.append({"text": native, "boxes": None})
            continue
        pixmap = page.get_pixmap(dpi=200)
        image = np.frombuffer(pixmap.samples, np.uint8).reshape(pixmap.height, pixmap.width, pixmap.n)
        bgr = np.ascontiguousarray(image[:, :, 2::-1])
        result = ocr.predict(bgr)[0]
        lines = reading_order([{"text": text, "box": [int(v) for v in box]}
                               for text, box in zip(result["rec_texts"], result["rec_boxes"])])
        size = (pixmap.width, pixmap.height, pixmap.width, pixmap.height)
        pages.append({"text": "\n".join(line["text"] for line in lines),
                      "boxes": [{"text": line["text"], "box": [round(v / d, 4) for v, d in zip(line["box"], size)]}
                                for line in lines]})
    return pages


def usable_text(text: str) -> bool:
    """A real text layer: enough words, no replacement or control characters (scans carry none or a sparse overlay)."""
    return (len(text.split()) >= 8 and sum(char.isalnum() for char in text) >= 40
            and "\ufffd" not in text and all(char.isprintable() or char.isspace() for char in text))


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
