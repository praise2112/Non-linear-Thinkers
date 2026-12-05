"""OCR invoice PDFs with a LightOnOCR-3 model served by vLLM, --workers invoices in flight.

Usage: envs/vllm/bin/python run_lighton.py <model id> <output dir> [--pdf-dir DIR] [--prompt-file F]
       [--text-first] [--max-tokens N] [extra vllm serve args...]
Without --pdf-dir it reads the bake-off sample ids from data/train. Starts `vllm serve` on 127.0.0.1,
writes <output dir>/<id>.txt (pages in order) as each invoice finishes, plus <output dir>.stats.jsonl
(one line per page), <output dir>.smi.log and <output dir>.server.log, then stops the server.
Ids whose .txt exists are skipped, so reruns resume.
"""
import argparse
import base64
import csv
import io
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx
import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PORT = 8017
MAX_TOKENS = 2048


def render_pages(pdf_path):
    """Render at 300 DPI, then shrink to a 2048 px longest edge (the card's target size)."""
    pages = []
    for page in pymupdf.open(pdf_path):
        pixmap = page.get_pixmap(dpi=300)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        image.thumbnail((2048, 2048))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        pages.append(base64.b64encode(buffer.getvalue()).decode())
    return pages


def transcribe(client, model_id, png_base64, prompt, text_first, max_tokens):
    # No prompt means image only: LightOnOCR's transcription mode. Other models take a task prompt.
    content = [{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png_base64}"}}]
    if prompt:
        content.insert(0 if text_first else 1, {"type": "text", "text": prompt})
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": max_tokens,
        "temperature": 0,
    }
    start = time.perf_counter()
    response = client.post(f"http://127.0.0.1:{PORT}/v1/chat/completions", json=payload, timeout=900)
    response.raise_for_status()
    body = response.json()
    choice = body["choices"][0]
    return choice["message"]["content"], {
        "seconds": round(time.perf_counter() - start, 2),
        "new_tokens": body["usage"]["completion_tokens"],
        "runaway": choice["finish_reason"] == "length",
    }


def transcribe_invoice(client, model_id, pdf_path, prompt, text_first, max_tokens):
    return [transcribe(client, model_id, png, prompt, text_first, max_tokens) for png in render_pages(pdf_path)]


def start_server(model_id, extra_args, log_path):
    command = ["vllm", "serve", model_id, "--host", "127.0.0.1", "--port", str(PORT), "--trust-remote-code",
               "--default-chat-template-kwargs", '{"enable_thinking": false}',
               "--limit-mm-per-prompt", '{"image": {"count": 1, "width": 2048, "height": 2048}}',
               "--max-model-len", "8192", "--gpu-memory-utilization", "0.85", *extra_args]
    vllm = shutil.which("vllm", path=str(Path(sys.executable).parent)) or "vllm"
    server = subprocess.Popen([vllm, *command[1:]],
                              stdout=log_path.open("a"), stderr=subprocess.STDOUT)
    while server.poll() is None:
        try:
            if httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=2).status_code == 200:
                return server
        except httpx.TransportError:
            pass
        time.sleep(2)
    raise RuntimeError(f"vllm serve exited with code {server.returncode}; see {log_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_id")
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--prompt-file", type=Path, help="task prompt sent with each page image")
    parser.add_argument("--text-first", action="store_true", help="put the prompt before the image")
    parser.add_argument("--max-tokens", type=int, default=MAX_TOKENS)
    args, extra_args = parser.parse_known_args()
    out_dir = args.out_dir
    prompt = args.prompt_file.read_text().strip() if args.prompt_file else None
    out_dir.mkdir(parents=True, exist_ok=True)
    side_file = out_dir.parent / out_dir.name
    if args.pdf_dir:
        pdfs = sorted(args.pdf_dir.glob("*.pdf"))
    else:
        with (ROOT / "explore/out/ocr_bakeoff_sample.csv").open() as sample:
            pdfs = [ROOT / f"data/train/{row['id']}.pdf" for row in csv.DictReader(sample)]
    todo = [pdf for pdf in pdfs if not (out_dir / f"{pdf.stem}.txt").exists()]
    print(f"{len(todo)} of {len(pdfs)} invoices to do", flush=True)
    if not todo:
        return

    smi = subprocess.Popen(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits", "-lms", "500"],
                           stdout=Path(f"{side_file}.smi.log").open("a"))
    server = None
    pages = runaways = 0
    try:
        server = start_server(args.model_id, extra_args, Path(f"{side_file}.server.log"))
        start = time.perf_counter()
        with httpx.Client() as client, ThreadPoolExecutor(args.workers) as pool, Path(f"{side_file}.stats.jsonl").open("a") as stats:
            futures = {pool.submit(transcribe_invoice, client, args.model_id, pdf, prompt, args.text_first, args.max_tokens): pdf.stem for pdf in todo}
            for future in as_completed(futures):
                invoice_id, results = futures[future], future.result()
                for number, (_, record) in enumerate(results, 1):
                    stats.write(json.dumps({"id": invoice_id, "page": number, **record}) + "\n")
                (out_dir / f"{invoice_id}.txt").write_text("\n\n".join(text for text, _ in results))
                pages += len(results)
                runaways += sum(record["runaway"] for _, record in results)
            wall = time.perf_counter() - start
            stats.write(json.dumps({"invoices": len(todo), "pages": pages, "wall_seconds": round(wall, 1),
                                    "seconds_per_page": round(wall / max(pages, 1), 2)}) + "\n")
    finally:
        if server:
            server.terminate()
            server.wait(timeout=120)
        smi.terminate()
    print(f"{len(todo)} invoices, {pages} pages in {wall:.1f} s, runaways: {runaways}")


if __name__ == "__main__":
    main()
