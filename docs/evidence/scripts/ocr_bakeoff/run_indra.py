"""OCR invoice PDFs with Indra OCR (ONNX, CPU), --workers invoices in parallel.

Usage: envs/indra/bin/python run_indra.py datalab-to/indra-ocr <output dir> [--pdf-dir DIR] [--workers 2] [--threads 2] [--mode ocr|auto]
Without --pdf-dir it reads the bake-off sample ids from data/train. Writes <output dir>/<id>.txt
(pages split by a blank line) and <output dir>.stats.jsonl (one line per page). Ids whose .txt
exists are skipped, so reruns resume. --mode auto reads a digital PDF's text layer instead of OCR.
"""
import argparse
import csv
import json
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

converter = None


def load_model(model_path, threads, mode):
    global converter
    import indra_ocr

    converter = indra_ocr.load(model_path, threads=threads, mode=mode, math=False, furniture=True)


def ocr_invoice(pdf_path):
    texts, records = [], []
    start = time.perf_counter()
    for number, page in converter.convert(pdf_path):
        seconds = time.perf_counter() - start
        texts.append(page.text)
        records.append({"page": number + 1, "seconds": round(seconds, 2), "source": page.source})
        start = time.perf_counter()
    return pdf_path.stem, texts, records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_id")
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--mode", choices=["ocr", "auto"], default="ocr")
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

    from huggingface_hub import snapshot_download

    model_path = snapshot_download(args.model_id)
    pages = 0
    start = time.perf_counter()
    with Pool(args.workers, initializer=load_model, initargs=(model_path, args.threads, args.mode)) as pool, \
            Path(f"{out_dir.parent / out_dir.name}.stats.jsonl").open("a") as stats:
        for invoice_id, texts, records in pool.imap_unordered(ocr_invoice, todo):
            for record in records:
                stats.write(json.dumps({"id": invoice_id, **record}) + "\n")
            (out_dir / f"{invoice_id}.txt").write_text("\n\n".join(texts))
            pages += len(texts)
            print(invoice_id, [record["seconds"] for record in records], flush=True)
        wall = time.perf_counter() - start
        stats.write(json.dumps({"invoices": len(todo), "pages": pages, "wall_seconds": round(wall, 1),
                                "seconds_per_page": round(wall / max(pages, 1), 2)}) + "\n")
    print(f"{len(todo)} invoices, {pages} pages in {wall:.1f} s")


if __name__ == "__main__":
    main()
