"""OCR invoice PDFs with Surya 2.5 full-page OCR, --workers invoices in flight.

Usage: envs/surya/bin/python run_surya.py datalab-to/surya-ocr-2.5-gguf <output dir> [--pdf-dir DIR] [--workers 1]
Without --pdf-dir it reads the bake-off sample ids from data/train. Surya spawns its own server,
chosen by its env vars: SURYA_INFERENCE_BACKEND=llamacpp (model = GGUF repo) with LLAMA_CPP_BINARY=<llama-server>
(CPU or CUDA build), or vllm (Docker). Writes <output dir>/<id>.txt (pages split by a blank line)
and <output dir>.stats.jsonl (one line per page). Ids whose .txt exists are skipped.
"""
import argparse
import csv
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pymupdf
from bs4 import BeautifulSoup
from PIL import Image
from surya import RecognitionPredictor, SuryaInferenceManager
from surya.settings import settings

ROOT = Path(__file__).resolve().parents[2]


def html_to_text(html):
    """Block HTML to plain text; a table row becomes one line with cells joined by ' | '."""
    soup = BeautifulSoup(html, "html.parser")
    for row in soup.find_all("tr"):
        cells = [cell.get_text(" ", strip=True) for cell in row.find_all(["td", "th"])]
        row.replace_with(" | ".join(cells) + "\n")
    return soup.get_text("\n", strip=True)


def ocr_invoice(predictor, pdf_path):
    texts, records = [], []
    for number, page in enumerate(pymupdf.open(pdf_path), 1):
        pixmap = page.get_pixmap(dpi=settings.IMAGE_DPI_HIGHRES)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        start = time.perf_counter()
        result = predictor([image], full_page=True, skip_labels=[])[0]
        records.append({"page": number, "seconds": round(time.perf_counter() - start, 2),
                        "blocks": len(result.blocks), "errors": sum(block.error for block in result.blocks)})
        texts.append("\n".join(html_to_text(block.html) for block in result.blocks if block.html))
    return texts, records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_id")
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--workers", type=int, default=1)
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

    settings.SURYA_GGUF_REPO = args.model_id
    manager = SuryaInferenceManager()
    manager.start()
    pages = 0
    try:
        predictor = RecognitionPredictor(manager)
        predictor.disable_tqdm = True
        start = time.perf_counter()
        with ThreadPoolExecutor(args.workers) as pool, Path(f"{out_dir.parent / out_dir.name}.stats.jsonl").open("a") as stats:
            futures = {pool.submit(ocr_invoice, predictor, pdf): pdf.stem for pdf in todo}
            for future in as_completed(futures):
                invoice_id, (texts, records) = futures[future], future.result()
                for record in records:
                    stats.write(json.dumps({"id": invoice_id, **record}) + "\n")
                (out_dir / f"{invoice_id}.txt").write_text("\n\n".join(texts))
                pages += len(texts)
                print(invoice_id, [record["seconds"] for record in records], flush=True)
            wall = time.perf_counter() - start
            stats.write(json.dumps({"invoices": len(todo), "pages": pages, "wall_seconds": round(wall, 1),
                                    "seconds_per_page": round(wall / max(pages, 1), 2)}) + "\n")
    finally:
        manager.stop()
    print(f"{len(todo)} invoices, {pages} pages in {wall:.1f} s")


if __name__ == "__main__":
    main()
