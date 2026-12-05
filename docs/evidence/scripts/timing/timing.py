"""Single-invoice latency through the whole pipeline on a warm OCR server, one invoice at a time.

Per timed invoice: LightOnOCR (ocr.py's client path) and PP-OCRv6 (a worker that loaded the model once)
run side by side, then the QR decode, then the Apertus pipeline with a fresh empty cache.
Usage: timing.py --pdf-dir D --warmup-ids F --timed-ids F --records F --out D --paddle-python P --paddle-ready F
"""

import argparse
import csv
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import httpx
import openai
import pymupdf

from invoice_pipeline import __main__ as pipeline
from invoice_pipeline import llm, ocr, qr_bill

STAGES = ["lighton", "paddle", "qr", "ocr_wall", "apertus", "total", "sequential_sum"]


class GatewayCapReached(BaseException):
    """A BaseException, so the pipeline cannot catch it and write the invoice as not_pay."""


class GatewayCounter:
    """Counts every HTTP request to the gateway, retries included, and refuses the one past the cap."""

    def __init__(self, cap: int):
        self.cap = cap
        self.requests = 0
        self.lock = threading.Lock()

    def __call__(self, request: httpx.Request):
        with self.lock:
            if self.requests >= self.cap:
                raise GatewayCapReached(f"{self.cap} gateway requests reached")
            self.requests += 1


def main():
    parser = argparse.ArgumentParser()
    for name in ("--pdf-dir", "--warmup-ids", "--timed-ids", "--records", "--out", "--paddle-python",
                 "--paddle-ready", "--paddle-worker"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--base-url", default=f"http://127.0.0.1:{ocr.PORT}/v1")
    parser.add_argument("--server-pid", type=int, required=True)
    parser.add_argument("--paddle-device", default="gpu")
    parser.add_argument("--max-gateway-calls", type=int, default=30)
    parser.add_argument("--paddle-wait", type=float, default=300, help="seconds of driver time after which "
                        "the timed runs start without PP-OCRv6 if it is still installing")
    args = parser.parse_args()

    counter = GatewayCounter(args.max_gateway_calls)
    llm.OpenAI = lambda **kwargs: openai.OpenAI(
        **kwargs, http_client=openai.DefaultHttpxClient(event_hooks={"request": [counter]}))
    dirs = {name: args.out / name for name in ("lighton", "paddle", "qr", "apertus")}
    for directory in dirs.values():
        directory.mkdir(parents=True, exist_ok=True)
    warmup = [args.pdf_dir / f"{i}.pdf" for i in args.warmup_ids.read_text().split()]
    timed = [args.pdf_dir / f"{i}.pdf" for i in args.timed_ids.read_text().split()]
    clock = time.perf_counter()

    # PP-OCRv6 starts only once vLLM is up, so it cannot take GPU memory while vLLM sizes its cache.
    while not server_healthy(args.base_url):
        os.kill(args.server_pid, 0)
        time.sleep(0.5)
    paddle = start_paddle(args) if args.paddle_ready.exists() else None
    log(f"server healthy after {time.perf_counter() - clock:.0f}s of driver time")

    with httpx.Client(timeout=900, limits=httpx.Limits(max_connections=None)) as client, \
            ProcessPoolExecutor() as renderer:
        for pdf in warmup:
            started = time.perf_counter()
            ocr.transcribe_invoice(client, args.base_url, pdf, renderer)
            qr_bill.decode_pdf(pdf)
            log(f"warm-up lighton+qr {pdf.stem}: {time.perf_counter() - started:.2f}s")

        while paddle is None and not args.paddle_ready.with_suffix(".failed").exists() \
                and time.perf_counter() - clock < args.paddle_wait:
            if args.paddle_ready.exists():
                paddle = start_paddle(args)
            time.sleep(0.5)
        if paddle:
            try:
                log(f"paddle worker {read_reply(paddle)}")
            except RuntimeError as error:
                log(str(error))
                paddle = None
        if paddle:
            for pdf in warmup:
                submit_paddle(paddle, pdf, args.out / "paddle_warmup")
                log(f"warm-up paddle {pdf.stem}: {read_reply(paddle)}s")
        else:
            log("PP-OCRv6 failed to install or is still installing: timed runs go without the second text")

        records = []
        for pdf in timed:
            try:
                records.append(time_invoice(pdf, args, dirs, client, renderer, paddle, counter))
            except GatewayCapReached as error:
                log(f"stopped: {error}")
                break
            log(json.dumps(records[-1]))
            with (args.out / "results.jsonl").open("a") as results:
                results.write(json.dumps(records[-1]) + "\n")
    summarize(records, counter.requests)


def time_invoice(pdf: Path, args, dirs: dict, client, renderer, paddle, counter: GatewayCounter) -> dict:
    """From the PDF on disk to the decision written, with each stage's wall-clock seconds."""
    with pymupdf.open(pdf) as document:
        record = {"id": pdf.stem, "pages": len(document)}
    started = time.perf_counter()
    if paddle:
        submit_paddle(paddle, pdf, dirs["paddle"])
    text = ocr.transcribe_invoice(client, args.base_url, pdf, renderer)
    ocr.write_text_atomically(dirs["lighton"] / f"{pdf.stem}.txt", text)
    record["lighton"] = time.perf_counter() - started

    qr_started = time.perf_counter()
    payloads = qr_bill.decode_pdf(pdf)
    ocr.write_text_atomically(dirs["qr"] / f"{pdf.stem}.json", json.dumps(payloads))
    record["qr"] = time.perf_counter() - qr_started
    if paddle:
        record["paddle"] = float(read_reply(paddle))
    record["ocr_wall"] = time.perf_counter() - started

    apertus_started = time.perf_counter()
    requests_before = counter.requests
    ids_csv = dirs["apertus"] / f"{pdf.stem}.ids.csv"
    ids_csv.write_text(f"id\n{pdf.stem}\n")
    out_csv = dirs["apertus"] / f"{pdf.stem}.csv"
    sys.argv = ["invoice_pipeline", "--ids", str(ids_csv), "--text-dir", str(dirs["lighton"]),
                "--qr-dir", str(dirs["qr"]), "--records", str(args.records),
                "--cache-dir", str(args.out / "apertus_cache" / pdf.stem), "--out", str(out_csv), "--workers", "1"]
    if paddle:
        sys.argv += ["--second-text-dir", str(dirs["paddle"])]
    try:
        pipeline.main()
        record["pipeline_status"] = 0
    except SystemExit as exit_:
        record["pipeline_status"] = exit_.code
    record["apertus"] = time.perf_counter() - apertus_started
    record["total"] = time.perf_counter() - started
    record["sequential_sum"] = record["lighton"] + record.get("paddle", 0) + record["qr"] + record["apertus"]
    record["gateway_calls"] = counter.requests - requests_before
    with out_csv.open() as decisions:
        record["decision"] = next(csv.DictReader(decisions))["disposition"]
    return record


def server_healthy(base_url: str) -> bool:
    try:
        return httpx.get(base_url.removesuffix("/v1") + "/health", timeout=2).status_code == 200
    except httpx.TransportError:
        return False


def start_paddle(args) -> subprocess.Popen:
    log("starting the PP-OCRv6 worker")
    return subprocess.Popen([str(args.paddle_python), str(args.paddle_worker), args.paddle_device], text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=(args.out / "paddle_worker.log").open("w"))


def submit_paddle(paddle: subprocess.Popen, pdf: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    paddle.stdin.write(f"{pdf}\t{out_dir}\n")
    paddle.stdin.flush()


def read_reply(paddle: subprocess.Popen) -> str:
    reply = paddle.stdout.readline()
    if not reply:
        raise RuntimeError(f"PP-OCRv6 worker exited with {paddle.wait()}; see paddle_worker.log")
    return reply.strip()


def summarize(records: list[dict], gateway_requests: int):
    log(f"{len(records)} timed invoices, {gateway_requests} gateway requests")
    for stage in STAGES:
        values = [record[stage] for record in records if stage in record]
        if values:
            log(f"{stage:15s} median {statistics.median(values):6.2f}s  min {min(values):6.2f}s  "
                f"max {max(values):6.2f}s")


def log(message: str):
    print(f"[timing] {message}", flush=True)


if __name__ == "__main__":
    main()
