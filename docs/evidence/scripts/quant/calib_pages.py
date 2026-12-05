"""Pick one page of every train invoice and save it with its bf16 LightOnOCR-3 transcription, as calibration data.

Usage: PYTHONPATH=ocr_src/src python calib_pages.py <train pdf dir> <out dir> [--base-url URL | --texts calib.jsonl]
Writes <out>/<id>_p<page>.png and <out>/calib.jsonl. Without --base-url it starts vllm serve on the pinned base model;
--texts reuses the transcriptions of an earlier run and only renders the pages.
"""
import argparse
import base64
import json
import random
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import httpx
import pymupdf
from PIL import Image

from invoice_pipeline.ocr import LONGEST_EDGE, PORT, start_server, transcribe_page


def render_page(pdf: Path, page: int, png: Path):
    """Same rendering as invoice_pipeline.ocr.render_pages, for one page."""
    pixmap = pymupdf.open(pdf)[page].get_pixmap(dpi=300)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    image.thumbnail((LONGEST_EDGE, LONGEST_EDGE))
    image.save(png, format="PNG")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf_dir", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--base-url")
    parser.add_argument("--texts", type=Path)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    server_pool = ThreadPoolExecutor(1)
    server = None if args.base_url or args.texts else server_pool.submit(start_server, args.out_dir / "vllm.log", [])
    pdfs = sorted(args.pdf_dir.glob("*.pdf"))
    chooser = random.Random(0)
    pages = []
    for pdf in pdfs:
        page = chooser.randrange(len(pymupdf.open(pdf)))
        pages.append((pdf.stem, page + 1, args.out_dir / f"{pdf.stem}_p{page + 1}.png"))
    with ProcessPoolExecutor(8) as pool:
        list(pool.map(render_page, [args.pdf_dir / f"{i}.pdf" for i, _, _ in pages], [p - 1 for _, p, _ in pages],
                      [png for _, _, png in pages]))
    print(f"{len(pages)} pages from {len(pdfs)} invoices, {sum(p > 1 for _, p, _ in pages)} after page 1", flush=True)
    if len(pages) < 300:
        raise SystemExit(f"only {len(pages)} calibration pages; expected one per train invoice")
    if args.texts:
        earlier = [json.loads(line) for line in args.texts.read_text().splitlines()]
        if [(r["id"], r["page"]) for r in earlier] != [(i, p) for i, p, _ in pages]:
            raise SystemExit(f"{args.texts} holds other pages")
        (args.out_dir / "calib.jsonl").write_text(args.texts.read_text())
        return

    server = server and server.result()
    base_url = args.base_url or f"http://127.0.0.1:{PORT}/v1"
    try:
        with httpx.Client(timeout=900) as client, ThreadPoolExecutor(64) as pool:
            answers = list(pool.map(
                lambda item: transcribe_page(client, base_url, base64.b64encode(item[2].read_bytes()).decode()), pages))
    finally:
        if server:
            server.terminate()
            server.wait(timeout=120)
    with (args.out_dir / "calib.jsonl").open("w") as out:
        for (invoice_id, page, png), (text, finish_reason) in zip(pages, answers):
            out.write(json.dumps({"id": invoice_id, "page": page, "image": png.name, "text": text,
                                  "finish_reason": finish_reason}) + "\n")
    print(f"wrote {len(answers)} transcriptions", flush=True)


if __name__ == "__main__":
    main()
