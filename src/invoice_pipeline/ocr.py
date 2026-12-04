"""OCR invoice PDFs into one <id>.txt per invoice with LightOnOCR-3, served by vLLM.

Without --base-url it starts `vllm serve` here; invoices with an <id>.txt are skipped, so reruns resume.
"""

import argparse
import base64
import io
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import (
    Executor,
    Future,
    ProcessPoolExecutor,
    ThreadPoolExecutor,
    as_completed,
)
from pathlib import Path

import httpx
import pymupdf
from PIL import Image

MODEL = "lightonai/LightOnOCR-3-4B"
REVISION = "b71010f095dc3735de7ee6b9969bff8f8f50b39a"
PORT = 8017
MAX_TOKENS = 5000
LONGEST_EDGE = 2048
SERVE_ARGS = [
    "--revision", REVISION,
    "--trust-remote-code",
    "--max-model-len", "12288",
    "--limit-mm-per-prompt", '{"image": {"count": 1, "width": 2048, "height": 2048}}',
    "--default-chat-template-kwargs", '{"enable_thinking": false}',
    "--gpu-memory-utilization", "0.85",
    # Guesses the next tokens from earlier output; at temperature 0 the kept text is the model's own.
    "--speculative-config", '{"method": "suffix", "num_speculative_tokens": 8}',
]


def main():
    parser = argparse.ArgumentParser(description="OCR invoice PDFs to <id>.txt with LightOnOCR-3.")
    parser.add_argument("--pdf-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--base-url", help="a running OpenAI-compatible server serving the model, "
                        "e.g. http://gpu-box:8000/v1; default: start vllm serve here")
    parser.add_argument("--workers", type=int, default=8, help="invoices in flight")
    parser.add_argument("--serve-args", default="", help="extra vllm serve arguments, which override "
                        "SERVE_ARGS, e.g. '--gpu-memory-utilization 0.95' on a 12 GB GPU")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    todo = pending_pdfs(args.pdf_dir, args.out_dir)
    print(f"{len(todo)} invoices to OCR into {args.out_dir}", flush=True)
    if not todo:
        return

    server = None
    base_url = args.base_url
    if base_url is None:
        log_path = args.out_dir.with_name(f"{args.out_dir.name}.vllm.log")
        server = start_server(log_path, shlex.split(args.serve_args))
        base_url = f"http://127.0.0.1:{PORT}/v1"
    try:
        failed = transcribe_all(todo, args.out_dir, base_url.rstrip("/"), args.workers)
    finally:
        if server:
            server.terminate()
            server.wait(timeout=120)
    if failed:
        sys.exit(f"{failed} invoices failed; rerun to retry them")


def pending_pdfs(pdf_dir: Path, out_dir: Path) -> list[Path]:
    pdfs = sorted(pdf_dir.glob("*.pdf"))
    return [pdf for pdf in pdfs if not (out_dir / f"{pdf.stem}.txt").exists()]


def write_text_atomically(path: Path, text: str):
    partial = path.with_name(path.name + ".part")
    partial.write_text(text)
    partial.replace(path)


def start_server(log_path: Path, extra_args: list[str]) -> subprocess.Popen:
    vllm = shutil.which("vllm")
    if vllm is None:
        sys.exit("vllm is not on PATH: install it (see README) or pass --base-url")
    print(f"starting vllm serve {MODEL}, log in {log_path}", flush=True)
    command = [vllm, "serve", MODEL, "--host", "127.0.0.1", "--port", str(PORT), *SERVE_ARGS, *extra_args]
    server = subprocess.Popen(command, stdout=log_path.open("a"), stderr=subprocess.STDOUT)
    while server.poll() is None:
        try:
            if httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=2).status_code == 200:
                return server
        except httpx.TransportError:
            pass
        time.sleep(2)
    raise RuntimeError(f"vllm serve exited with code {server.returncode}; see {log_path}")


def transcribe_all(pdfs: list[Path], out_dir: Path, base_url: str, workers: int) -> int:
    """Write each invoice's text as it finishes; return how many failed."""
    failed = 0
    limits = httpx.Limits(max_connections=None)
    with httpx.Client(timeout=900, limits=limits) as client, ThreadPoolExecutor(workers) as pool, \
            ProcessPoolExecutor() as renderer:
        futures = {pool.submit(transcribe_invoice, client, base_url, pdf, renderer): pdf.stem for pdf in pdfs}
        for done, future in enumerate(as_completed(futures), 1):
            invoice_id = futures[future]
            try:
                text = future.result()
            except httpx.HTTPError as error:
                failed += 1
                print(f"{invoice_id}: {error!r}", flush=True)
                continue
            write_text_atomically(out_dir / f"{invoice_id}.txt", text)
            print(f"{done}/{len(pdfs)} {invoice_id}", flush=True)
    return failed


def transcribe_invoice(client: httpx.Client, base_url: str, pdf_path: Path, renderer: Executor) -> str:
    return transcribe_rendered(client, base_url, pdf_path.stem, render_pages(pdf_path, renderer))


def render_pages(pdf_path: Path, renderer: Executor) -> list[Future[str]]:
    with pymupdf.open(pdf_path) as document:
        return [renderer.submit(render_page, pdf_path, number) for number in range(len(document))]


def transcribe_rendered(client: httpx.Client, base_url: str, invoice_id: str, renders: list[Future[str]]) -> str:
    """Each page goes to the server as soon as it is rendered; the text keeps the page order."""
    with ThreadPoolExecutor(max(len(renders), 1)) as pages_pool:
        answers = list(pages_pool.map(lambda render: transcribe_page(client, base_url, render.result()), renders))
    for number, (_, finish_reason) in enumerate(answers, 1):
        if finish_reason == "length":
            print(f"{invoice_id} page {number}: cut at {MAX_TOKENS} tokens", flush=True)
    return "\n\n".join(text for text, _ in answers)


def render_page(pdf_path: Path, number: int) -> str:
    """The page as a base64 PNG, rendered at 300 dpi and shrunk to fit LONGEST_EDGE."""
    with pymupdf.open(pdf_path) as document:
        pixmap = document[number].get_pixmap(dpi=300)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    image.thumbnail((LONGEST_EDGE, LONGEST_EDGE))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", compress_level=1)
    return base64.b64encode(buffer.getvalue()).decode()


def transcribe_page(client: httpx.Client, base_url: str, png_base64: str) -> tuple[str, str]:
    # The image alone, with no prompt, is LightOnOCR's transcription mode.
    image = {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png_base64}"}}
    request = {"model": MODEL, "messages": [{"role": "user", "content": [image]}],
               "max_tokens": MAX_TOKENS, "temperature": 0}
    try:
        response = client.post(f"{base_url}/chat/completions", json=request)
    except httpx.TransportError:
        # Under heavy load vLLM's server sometimes drops a connection; one retry recovers it.
        response = client.post(f"{base_url}/chat/completions", json=request)
    response.raise_for_status()
    choice = response.json()["choices"][0]
    return choice["message"]["content"], choice["finish_reason"]


if __name__ == "__main__":
    main()
