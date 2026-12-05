"""Convert invoice PDFs to markdown with docling's VLM pipeline, Granite Docling served by vLLM.

Usage: python run_docling.py <model id> <output dir> --pdf-dir DIR [--workers 8] [--limit N] [extra vllm serve args...]
Starts `vllm serve` on 127.0.0.1; docling renders pages and asks the server for DocTags.
Writes <output dir>/<id>.txt (docling markdown) as each invoice finishes, plus <output dir>.stats.jsonl
(one line per page, the invoice's time split evenly) and <output dir>.server.log. Ids whose .txt exists are skipped.
"""
import argparse
import json
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx
from docling.datamodel import vlm_model_specs
from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import VlmPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.pipeline.vlm_pipeline import VlmPipeline

PORT = 8019
local = threading.local()


def start_server(model_id, extra_args, log_path):
    vllm = shutil.which("vllm", path=str(Path(sys.executable).parent)) or "vllm"
    command = [vllm, "serve", model_id, "--host", "127.0.0.1", "--port", str(PORT),
               "--max-model-len", "8192", "--gpu-memory-utilization", "0.85", *extra_args]
    server = subprocess.Popen(command, stdout=log_path.open("a"), stderr=subprocess.STDOUT)
    while server.poll() is None:
        try:
            if httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=2).status_code == 200:
                return server
        except httpx.TransportError:
            pass
        time.sleep(2)
    raise RuntimeError(f"vllm serve exited with code {server.returncode}; see {log_path}")


def build_converter(model_id):
    vlm = vlm_model_specs.GRANITEDOCLING_VLLM_API.model_copy(deep=True)
    vlm.url = f"http://127.0.0.1:{PORT}/v1/chat/completions"
    # The model card decodes with special tokens kept; DocTags parsing needs them.
    vlm.params.update(model=model_id, skip_special_tokens=False)
    vlm.timeout = 600
    options = VlmPipelineOptions(enable_remote_services=True, vlm_options=vlm)
    return DocumentConverter(format_options={
        InputFormat.PDF: PdfFormatOption(pipeline_cls=VlmPipeline, pipeline_options=options)})


def convert_invoice(model_id, pdf_path):
    # One converter per thread: docling does not promise a shared one is thread-safe.
    if not hasattr(local, "converter"):
        local.converter = build_converter(model_id)
    start = time.perf_counter()
    result = local.converter.convert(pdf_path, raises_on_error=False)
    return result.status, result.document.export_to_markdown(), len(result.pages), time.perf_counter() - start


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_id")
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--pdf-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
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
    pages = 0
    try:
        start = time.perf_counter()
        with ThreadPoolExecutor(args.workers) as pool, Path(f"{side_file}.stats.jsonl").open("a") as stats:
            futures = {pool.submit(convert_invoice, args.model_id, pdf): pdf.stem for pdf in todo}
            for future in as_completed(futures):
                invoice_id = futures[future]
                status, markdown, page_count, seconds = future.result()
                for number in range(1, page_count + 1):
                    stats.write(json.dumps({"id": invoice_id, "page": number,
                                            "seconds": round(seconds / max(page_count, 1), 2)}) + "\n")
                (out_dir / f"{invoice_id}.txt").write_text(markdown)
                pages += page_count
                flag = "" if status == ConversionStatus.SUCCESS else f" {status.value}"
                print(invoice_id, page_count, f"{seconds:.1f} s{flag}", flush=True)
            wall = time.perf_counter() - start
            stats.write(json.dumps({"invoices": len(todo), "pages": pages, "wall_seconds": round(wall, 1),
                                    "seconds_per_page": round(wall / max(pages, 1), 2)}) + "\n")
    finally:
        server.terminate()
        server.wait(timeout=120)
    print(f"{len(todo)} invoices, {pages} pages in {wall:.1f} s")


if __name__ == "__main__":
    main()
