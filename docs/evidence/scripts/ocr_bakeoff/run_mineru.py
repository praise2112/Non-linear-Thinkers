"""OCR invoice PDFs with MinerU 2.5's two-step VLM (layout, then per-block text) served by vLLM.

Usage: python run_mineru.py <model id> <output dir> --pdf-dir DIR [--workers 16] [--limit N] [extra vllm serve args...]
Starts `vllm serve` on 127.0.0.1 and drives it with mineru_vl_utils' http client. Writes <output dir>/<id>.txt
(pages in order, MinerU markdown with HTML entities in tables decoded) as each invoice finishes, plus <output dir>.stats.jsonl (one line per page,
the invoice's time split evenly) and <output dir>.server.log. Ids whose .txt exists are skipped.
"""
import argparse
import asyncio
import html
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pymupdf
from mineru_vl_utils import MinerUClient
from mineru_vl_utils.post_process.json2markdown import json2md
from PIL import Image

PORT = 8018


def render_pages(pdf_path):
    # MinerU renders PDFs at 200 DPI.
    pages = []
    for page in pymupdf.open(pdf_path):
        pixmap = page.get_pixmap(dpi=200)
        pages.append(Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples))
    return pages


def start_server(model_id, extra_args, log_path):
    vllm = shutil.which("vllm", path=str(Path(sys.executable).parent)) or "vllm"
    command = [vllm, "serve", model_id, "--host", "127.0.0.1", "--port", str(PORT),
               "--gpu-memory-utilization", "0.85", *extra_args]
    server = subprocess.Popen(command, stdout=log_path.open("a"), stderr=subprocess.STDOUT)
    while server.poll() is None:
        try:
            if httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=2).status_code == 200:
                return server
        except httpx.TransportError:
            pass
        time.sleep(2)
    raise RuntimeError(f"vllm serve exited with code {server.returncode}; see {log_path}")


async def transcribe_all(client, todo, workers, out_dir, stats):
    requests = asyncio.Semaphore(64)
    invoice_slots = asyncio.Semaphore(workers)

    async def transcribe_invoice(pdf_path):
        async with invoice_slots:
            images = await asyncio.to_thread(render_pages, pdf_path)
            start = time.perf_counter()
            results = await client.aio_batch_two_step_extract(images, semaphore=requests)
            return pdf_path.stem, [html.unescape(json2md(blocks)) for blocks in results], time.perf_counter() - start

    pages = 0
    for finished in asyncio.as_completed([transcribe_invoice(pdf) for pdf in todo]):
        invoice_id, page_texts, seconds = await finished
        for number in range(1, len(page_texts) + 1):
            stats.write(json.dumps({"id": invoice_id, "page": number,
                                    "seconds": round(seconds / len(page_texts), 2)}) + "\n")
        (out_dir / f"{invoice_id}.txt").write_text("\n\n".join(page_texts))
        pages += len(page_texts)
        print(invoice_id, len(page_texts), f"{seconds:.1f} s", flush=True)
    await client.aclose()
    return pages


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_id")
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--pdf-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--limit", type=int)
    args, extra_args = parser.parse_known_args()
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    side_file = out_dir.parent / out_dir.name
    pdfs = sorted(args.pdf_dir.glob("*.pdf"))[:args.limit]
    todo = [pdf for pdf in pdfs if not (out_dir / f"{pdf.stem}.txt").exists()]
    print(f"{len(todo)} of {len(pdfs)} invoices to do", flush=True)
    if not todo:
        return

    server = start_server(args.model_id, extra_args, Path(f"{side_file}.server.log"))
    try:
        client = MinerUClient(backend="http-client", model_name=args.model_id,
                              server_url=f"http://127.0.0.1:{PORT}", use_tqdm=False)
        start = time.perf_counter()
        with Path(f"{side_file}.stats.jsonl").open("a") as stats:
            pages = asyncio.run(transcribe_all(client, todo, args.workers, out_dir, stats))
            wall = time.perf_counter() - start
            stats.write(json.dumps({"invoices": len(todo), "pages": pages, "wall_seconds": round(wall, 1),
                                    "seconds_per_page": round(wall / max(pages, 1), 2)}) + "\n")
    finally:
        server.terminate()
        server.wait(timeout=120)
    print(f"{len(todo)} invoices, {pages} pages in {wall:.1f} s")


if __name__ == "__main__":
    main()
