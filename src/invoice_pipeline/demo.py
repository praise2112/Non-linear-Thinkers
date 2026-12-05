"""A web page to drop one invoice PDF into and watch it go through each stage to a decision.

Live: LightOnOCR at --ocr-base-url, PP-OCRv6 kept loaded, Apertus through LLM_*. Replay: --text-dir and
--second-text-dir give the OCR texts by PDF name, and --offline answers only from the Apertus cache.
--samples-dir offers its PDFs on the page, to run with one click.
"""

import argparse
import base64
import importlib.metadata
import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, wait
from dataclasses import asdict
from datetime import date
from html import unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pymupdf
from dotenv import dotenv_values

from qr_pipeline import evidence
from qr_pipeline.checks import Records as TeammateRecords
from qr_pipeline.llm import ApertusClient as TeammateClient
from qr_pipeline.pipeline import process_invoice
from utils.constants import Country
from utils.models import InvoiceExtraction

from . import decision, extraction, totals
from .checks import Records
from .llm import REPAIR, ApertusClient
from .ocr import SERVE_ARGS, render_pages, transcribe_rendered
from .predict import predict
from .printed import is_printed_amount, is_printed_code, parse_date
from .qr_bill import decode_pdf
from .second_ocr import usable_text

PAGE = Path(__file__).with_name("demo.html")
APERTUS_MODELS = ["apertus-v1-5-8b", "apertus-v1-5-70b"]
CALL_NAMES = {
    extraction.SYSTEM: "fields read",
    totals.TOTALS_SYSTEM: "totals read",
    extraction.NUMBER_SYSTEM: "number re-ask",
    extraction.UID_SYSTEM: "UID re-ask",
    extraction.CURRENCY_SYSTEM: "currency re-ask",
    extraction.TERMS_SYSTEM: "due date from the payment terms",
    extraction.COUNTRY_SYSTEM: "country re-ask",
    extraction.ADDRESS_SYSTEM: "issuer address re-ask",
    extraction.IBAN_SYSTEM: "IBAN re-ask",
    decision.SYSTEM: "decision",
}
FIELDS = [
    ("Invoice number", "number"),
    ("Issue date", "issued_on"),
    ("Due date", "due_on"),
    ("Currency", "currency"),
    ("Issuer", "issuer.name"),
    ("Street", "issuer.address.street"),
    ("House number", "issuer.address.house_number"),
    ("ZIP", "issuer.address.zip"),
    ("City", "issuer.address.city"),
    ("Country", "issuer.address.country"),
    ("UID", "issuer.uid"),
    ("Subtotal", "subtotal"),
    ("Total", "total"),
    ("IBAN", "payment.iban"),
    ("Reference", "payment.reference"),
]
# A short value is located on the line that also prints its neighbour, when there is one.
NEAR = {
    "issuer.address.house_number": "issuer.address.street",
    "issuer.address.zip": "issuer.address.city",
    "issuer.address.city": "issuer.address.zip",
}
DATE_LIKE = re.compile(
    r"\d{4}-\d{2}-\d{2}|\d{1,2}\s?[./-]\s?\d{1,2}\s?[./-]\s?\d{2,4}"
    r"|\d{1,2}\.?\s+[^\W\d_]{3,}\.?\s+\d{4}|[^\W\d_]{3,}\.?\s+\d{1,2},?\s+\d{4}"
)
MAX_PDF_BYTES = 30_000_000
# The parts a viewer may switch off to see what each contributes, with what switching it off means.
SWITCHES = {
    "second_ocr": ("PP-OCRv6", "no second text: no printed spellings, the checks see the LightOnOCR text only"),
    "qr": ("QR code", "the payment QR code is not decoded, so nothing is compared with it"),
    "totals": ("Totals read", "Apertus does not read the totals block, so the sums cannot be checked"),
    "reasks": ("Re-asks", "a field a check rejects is not asked again, and failed sums are not re-checked"),
    "records": ("Company records", "no check against vendors, paid invoices and the blacklist"),
    "iban_check": ("Two-IBAN check", "an invoice printing a second valid IBAN is not held for it"),
    "apertus_decision": ("Apertus decision", "code decides instead: not_pay if any check failed, else pay, with no sentence"),
}
# The teammate pipeline (src/qr_pipeline) runs instead of ours when the page asks for it, with its own model.
PIPELINES = {"ours": "8B pipeline (main submission)", "aditya": "70B pipeline (second submission)"}
DECIDERS = {"explain_holds": "Code decides, Apertus explains holds", "apertus": "Apertus decides (as submitted)"}
TEAMMATE_MODEL = "apertus-v1-5-70b-thinking"
TEAMMATE_REREAD = "Copy only the requested fields"
TEAMMATE_UNAVAILABLE = {
    "totals": "the 70B pipeline reads the totals in its one extract call; there is no separate totals read",
    "iban_check": "the 70B pipeline has no two-IBAN check",
    "apertus_decision": "the 70B pipeline already decides in code",
}
RECORD_RULES = frozenset({"uid_unknown", "already_paid", "blacklisted", "iban_mismatch"})
REASK_SYSTEMS = frozenset({
    extraction.NUMBER_SYSTEM, extraction.UID_SYSTEM, extraction.CURRENCY_SYSTEM, extraction.TERMS_SYSTEM,
    extraction.COUNTRY_SYSTEM, extraction.ADDRESS_SYSTEM, extraction.IBAN_SYSTEM,
})


def main():
    parser = argparse.ArgumentParser(description="Serve the demo page: drop an invoice PDF, watch every stage.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--ocr-base-url", help="live: the LightOnOCR server, e.g. http://127.0.0.1:8017/v1")
    parser.add_argument("--text-dir", type=Path, help="replay: LightOnOCR's <id>.txt per invoice, found by PDF name")
    parser.add_argument("--second-text-dir", type=Path, help="replay: PP-OCRv6's <id>.txt per invoice")
    parser.add_argument("--second-python", default=sys.executable,
                        help="live: the Python that has paddleocr, kept running with the model loaded")
    parser.add_argument("--second-device", choices=["cpu", "gpu"], default="cpu")
    parser.add_argument("--offline", action="store_true", help="answer only from the Apertus cache, 0 gateway calls")
    parser.add_argument("--records", type=Path, default=Path("data/elsinore.sqlite"))
    parser.add_argument("--cache-dir", type=Path, default=Path(".cache/apertus"))
    parser.add_argument("--no-cache", action="store_true", help="live: ask Apertus on every run, never reuse an answer")
    parser.add_argument("--samples-dir", type=Path, help="PDFs the page offers as one-click samples")
    args = parser.parse_args()
    if (args.ocr_base_url is None) == (args.text_dir is None):
        parser.error("give exactly one of --ocr-base-url (live) and --text-dir (replay)")
    if args.no_cache and args.offline:
        parser.error("--no-cache needs the gateway; --offline answers only from the cache")
    os.environ.update({name: value for name, value in dotenv_values().items() if value})

    work_dir = Path(tempfile.mkdtemp(prefix="invoice-demo-"))
    second_ocr = None
    if args.ocr_base_url and args.second_text_dir is None:
        print("loading PP-OCRv6", flush=True)
        second_ocr = SecondOcr(args.second_python, args.second_device, work_dir / "second_ocr")
    readers = {}
    cache_dir = work_dir / "apertus" if args.no_cache else args.cache_dir
    for model in dict.fromkeys([os.environ["LLM_NAME"], *APERTUS_MODELS]):
        readers[model] = ObservedClient(model, cache_dir, offline=args.offline, forget=args.no_cache)
        if readers[model].client:
            # On stage a stuck call must end in an error the page shows, not in minutes of retries.
            readers[model].client = readers[model].client.with_options(timeout=60, max_retries=2)
    demo = Demo(
        readers=readers,
        records=Records(args.records),
        teammate_records=None if args.offline else TeammateRecords(args.records),
        ocr_base_url=args.ocr_base_url,
        text_dir=args.text_dir,
        second_text_dir=args.second_text_dir,
        second_ocr=second_ocr,
        work_dir=work_dir,
        stack=runtime_stack(args, second_ocr is not None),
    )
    server = ThreadingHTTPServer((args.host, args.port), handler_for(demo, sample_pdfs(args.samples_dir)))
    print(f"demo on http://{args.host}:{args.port} ({demo.mode()})", flush=True)
    server.serve_forever()


def runtime_stack(args: argparse.Namespace, second_ocr_live: bool) -> list[list[str]]:
    """What runs behind the page, as (role, what) rows, read from the running parts where they can say."""
    rows = []
    if args.ocr_base_url:
        try:
            gpu = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True,
                                 text=True, timeout=10, check=True).stdout.splitlines()[0]
            rows.append(["GPU", gpu])
        except (OSError, subprocess.SubprocessError, IndexError):
            pass
        speculative = json.loads(SERVE_ARGS[SERVE_ARGS.index("--speculative-config") + 1])["method"]
        try:
            vllm = "vLLM " + httpx.get(args.ocr_base_url.rstrip("/").removesuffix("/v1") + "/version", timeout=5).json()["version"]
        except (httpx.HTTPError, ValueError, KeyError):
            vllm = "vLLM"
        rows.append(["OCR", f"LightOnOCR-3 4B, bf16, {vllm}, {speculative} speculative decoding"])
    else:
        rows.append(["OCR", "LightOnOCR-3 4B texts, replayed from the cache"])
    if second_ocr_live:
        paddle = subprocess.run([*shlex.split(args.second_python), "-c",
                                 "import importlib.metadata as m; print(m.version('paddleocr'))"],
                                capture_output=True, text=True, timeout=60, check=True).stdout.strip()
        rows.append(["Second OCR", f"PP-OCRv6 medium, paddleocr {paddle}, on the {args.second_device}"])
    elif args.second_text_dir:
        rows.append(["Second OCR", "PP-OCRv6 medium texts, replayed from the cache"])
    rows.append(["QR code", f"zxing-cpp {importlib.metadata.version('zxing-cpp')}"])
    if args.offline:
        rows.append(["Apertus", "cached answers only"])
    else:
        rows.append(["Apertus", "through the event gateway" + (", asked fresh on every run" if args.no_cache else "")])
    return rows


class ObservedClient(ApertusClient):
    """Tells the invoice being shown about each Apertus request as it ends."""

    on_call: Callable[[dict], None] = staticmethod(lambda call: None)

    def __init__(self, model: str, cache_dir: Path, offline: bool = False, forget: bool = False):
        super().__init__(model, cache_dir, offline)
        self.forget = forget

    def cached_answer(self, messages: list[dict], schema: dict, max_tokens: int) -> dict:
        started = time.monotonic()
        record = super().cached_answer(messages, schema, max_tokens)
        if self.forget:
            # Only safe on a cache dir private to this server: a forgetting client empties it after every call.
            for path in self.cache_dir.glob("*.json"):
                path.unlink(missing_ok=True)
        self.on_call({"name": call_name(messages), "seconds": round(time.monotonic() - started, 2),
                      "answered": record["answer"] is not None})
        return record


def parse_switches(header: str | None) -> frozenset[str]:
    """The switched-off parts from a comma-separated header; an unknown name is refused."""
    names = frozenset(name.strip() for name in (header or "").split(",") if name.strip())
    unknown = names - SWITCHES.keys()
    if unknown:
        raise ValueError(f"unknown parts {', '.join(sorted(unknown))}; known: {', '.join(SWITCHES)}")
    return names


def parse_decider(header: str | None) -> str:
    """Who decides for our pipeline, Apertus by default as in the batch run; an unknown name is refused."""
    name = header or "apertus"
    if name not in DECIDERS:
        raise ValueError(f"unknown decider {name}; known: {', '.join(DECIDERS)}")
    return name


def parse_pipeline(header: str | None, off: frozenset[str]) -> str:
    """The pipeline the page asked for, ours by default; a switch with no counterpart in it is refused."""
    name = header or "ours"
    if name not in PIPELINES:
        raise ValueError(f"unknown pipeline {name}; known: {', '.join(PIPELINES)}")
    unavailable = off & TEAMMATE_UNAVAILABLE.keys() if name == "aditya" else set()
    if unavailable:
        raise ValueError("; ".join(TEAMMATE_UNAVAILABLE[part] for part in sorted(unavailable)))
    return name


class ObservedTeammateClient(TeammateClient):
    """The teammate's Apertus client on a cache dir of its own for one run; reports each request as it ends.
    With re-asks switched off its reread is answered empty, as if never made."""

    def __init__(self, cache_dir: Path, on_call: Callable[[dict], None], off: frozenset[str] = frozenset()):
        super().__init__(TEAMMATE_MODEL, cache_dir)
        self.client = self.client.with_options(timeout=120, max_retries=2)
        self.on_call = on_call
        self.off = off

    def json_answer(self, system: str, user: str, schema: dict, max_tokens: int) -> dict:
        reread = system.startswith(TEAMMATE_REREAD, system.find("\n") + 1)
        if reread and "reasks" in self.off:
            return {}
        started = time.monotonic()
        try:
            return super().json_answer(system, user, schema, max_tokens)
        finally:
            self.on_call({"name": "reread" if reread else "fields read", "seconds": round(time.monotonic() - started, 2),
                          "answered": True})


def rules_off(off: frozenset[str]) -> frozenset[str]:
    rules = set(RECORD_RULES) if "records" in off else set()
    if "iban_check" in off:
        rules.add("iban_unconfirmed")
    return frozenset(rules)


class SwitchedReader:
    """An Apertus reader with the switched-off calls answered empty, as if never made; other calls go through.
    Without re-asks the totals re-check returns the first read unchanged."""

    def __init__(self, reader: ApertusClient, off: frozenset[str]):
        self.reader = reader
        self.off = off

    def json_answer(self, system: str, user: str, schema: dict, max_tokens: int,
                    follow_up: tuple[str, str] | None = None) -> dict:
        if "totals" in self.off and system == totals.TOTALS_SYSTEM:
            return {}
        if "reasks" in self.off and system in REASK_SYSTEMS:
            return {}
        if "reasks" in self.off and system == totals.TOTALS_SYSTEM and follow_up:
            return json.loads(follow_up[0])
        return self.reader.json_answer(system, user, schema, max_tokens, follow_up=follow_up)


def call_name(messages: list[dict]) -> str:
    name = CALL_NAMES.get(messages[0]["content"], "other")
    if len(messages) > 2:
        name = "totals re-check" if name == "totals read" else f"{name}, second turn"
    if messages[1]["content"].endswith(REPAIR):
        name += ", asked again for valid JSON"
    return name


class SecondOcr:
    """PP-OCRv6 kept loaded in its own Python (second_ocr.py --serve); one PDF at a time.
    A worker that died is started again on the next PDF."""

    def __init__(self, python: str, device: str, out_dir: Path):
        self.command = [*shlex.split(python), "-m", "invoice_pipeline.second_ocr", "--serve",
                        "--device", device, "--out-dir", str(out_dir)]
        self.out_dir = out_dir
        self.lock = threading.Lock()
        self.start()

    def start(self):
        self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                        env={**os.environ, "PYTHONPATH": str(Path(__file__).parents[1])})
        self.read_until(lambda line: line == "ready")

    def text(self, pdf_path: Path) -> str:
        out_path = str(self.out_dir / f"{pdf_path.stem}.txt")
        with self.lock:
            if self.process.poll() is not None:
                self.start()
            self.process.stdin.write(f"{pdf_path}\n")
            self.process.stdin.flush()
            line = self.read_until(lambda line: line == out_path or line.startswith(f"{out_path}\t"))
        if line != out_path:
            raise RuntimeError(f"PP-OCRv6 failed: {line.split(chr(9), 1)[1]}")
        return Path(out_path).read_text()

    def read_until(self, wanted: Callable[[str], bool]) -> str:
        """Paddle's own output lines are skipped."""
        for line in self.process.stdout:
            if wanted(line.rstrip("\n")):
                return line.rstrip("\n")
        raise RuntimeError(f"PP-OCRv6 stopped with code {self.process.wait()}")


class Demo:
    """The kept state: Apertus client, records, OCR connections. One invoice runs at a time."""

    def __init__(self, readers: dict[str, ObservedClient], records: Records, ocr_base_url: str | None,
                 text_dir: Path | None, second_text_dir: Path | None, second_ocr: SecondOcr | None,
                 work_dir: Path, stack: list[list[str]] | None = None, teammate_records: TeammateRecords | None = None):
        """Without teammate_records (an offline demo) only our pipeline is offered."""
        self.readers = readers
        self.teammate_records = teammate_records
        self.default_model = next(iter(readers))
        self.stack = stack or []
        self.records = records
        self.ocr_base_url = ocr_base_url.rstrip("/") if ocr_base_url else None
        self.text_dir = text_dir
        self.second_text_dir = second_text_dir
        self.second_ocr = second_ocr
        self.work_dir = work_dir
        self.busy = threading.Lock()
        self.http = httpx.Client(timeout=120, limits=httpx.Limits(max_connections=None))
        self.renderer = ProcessPoolExecutor(4)

    def mode(self) -> dict:
        reader = self.readers[self.default_model]
        return {
            "ocr": f"LightOnOCR live at {self.ocr_base_url}" if self.ocr_base_url else f"cached texts in {self.text_dir}",
            "second_ocr": ("PP-OCRv6 live" if self.second_ocr else f"cached texts in {self.second_text_dir}"
                           if self.second_text_dir else "off"),
            "apertus": f"{reader.model}, " + ("cache only" if reader.client is None else "live gateway"),
            "replay": self.ocr_base_url is None,
            "models": list(self.readers),
            "stack": self.stack,
            "switches": [[name, label, effect] for name, (label, effect) in SWITCHES.items()],
            "deciders": [[name, label] for name, label in DECIDERS.items()],
            "pipelines": [[name, label] for name, label in PIPELINES.items()
                          if name == "ours" or self.teammate_records is not None],
            "teammate_model": TEAMMATE_MODEL,
            "teammate_unavailable": TEAMMATE_UNAVAILABLE,
        }

    def run(self, pdf_path: Path, emit: Callable[[dict], None], model: str | None = None,
            off: frozenset[str] = frozenset(), pipeline: str = "ours", decider: str = "apertus"):
        """Emits one event per stage, each with its time since the drop, and always ends with done.
        model picks one of the readers, the first by default; off names the parts switched off;
        pipeline "aditya" runs the teammate pipeline, always live, on a cache dir emptied after the run;
        decider picks who decides for our pipeline, and the "apertus_decision" switch makes it code."""
        started = time.monotonic()

        def emit_at(stage: str, **details):
            emit({"stage": stage, "at": round(time.monotonic() - started, 2), **details})

        calls = 0

        def on_call(call: dict):
            nonlocal calls
            calls += 1
            emit_at("call", **call)

        teammate_cache = Path(tempfile.mkdtemp(dir=self.work_dir, prefix="teammate-")) if pipeline == "aditya" else None
        try:
            if teammate_cache:
                reader = ObservedTeammateClient(teammate_cache, on_call, off)
            else:
                reader = self.readers[model or self.default_model]
                reader.on_call = on_call
            gateway_before, tokens_before = reader.gateway_calls, reader.tokens
            with ThreadPoolExecutor(4) as side:
                self.predict_streamed(pdf_path, reader, side, emit_at, off, teammate=teammate_cache is not None,
                                      decider="code" if "apertus_decision" in off else decider)
        except Exception as error:  # noqa: BLE001
            # Any failure ends this invoice on the page and in the log; the server keeps serving.
            traceback.print_exc()
            emit_at("error", message=repr(error))
        finally:
            if teammate_cache:
                shutil.rmtree(teammate_cache, ignore_errors=True)
        emit_at("done", calls=calls, gateway_calls=reader.gateway_calls - gateway_before,
                tokens=reader.tokens - tokens_before)

    def predict_streamed(self, pdf_path: Path, reader: ObservedClient | ObservedTeammateClient,
                         side: ThreadPoolExecutor, emit_at: Callable[..., None], off: frozenset[str] = frozenset(),
                         teammate: bool = False, decider: str = "apertus"):
        with pymupdf.open(pdf_path) as document:
            thumbnails = [thumbnail(page) for page in document]
        emit_at("pdf", name=pdf_path.name, pages=len(thumbnails), thumbnails=thumbnails, off=sorted(off),
                decider="code" if teammate else decider)
        decoder = evidence.decode_pdf if teammate else decode_pdf
        qr = side.submit(lambda: None) if "qr" in off else side.submit(decoder, pdf_path)
        qr.add_done_callback(lambda done: done.exception() or emit_at(
            "qr", payloads=shown_payloads(done.result(), teammate), off="qr" in off))
        second = side.submit(lambda: None) if "second_ocr" in off else side.submit(self.second_text, pdf_path)
        second.add_done_callback(lambda done: done.exception() or emit_at(
            "second_text", source=self.mode()["second_ocr"], lines=(done.result() or "").count("\n"),
            off="second_ocr" in off))
        second.add_done_callback(lambda done: emit_at("boxes", pages=page_boxes(pdf_path, self.ocr_boxes(pdf_path))))

        if self.ocr_base_url:
            renders = render_pages(pdf_path, self.renderer)
            first = side.submit(transcribe_rendered, self.http, self.ocr_base_url, pdf_path.stem, renders)
            wait(renders)
            emit_at("pages_rendered", pages=len(renders))
            text = first.result()
        else:
            text = cached_text(self.text_dir, pdf_path)
        lines = plain_lines(text)
        emit_at("ocr_text", lines=lines, source=self.mode()["ocr"])

        def report(stage: str, value: object):
            emit_at(stage, **as_json(stage, value, lines))

        if teammate:
            result = process_invoice(reader, text, second.result() or "", self.teammate_records, qr=qr.result(),
                                     spelling_pages=None if "second_ocr" in off else evidence.spelling_pages(pdf_path),
                                     report=report, rules_off=rules_off(off))
            result = {"id": pdf_path.stem, **{key: result[key] for key in ("extraction", "decision", "apertus_reason",
                                                                           "rules_fired")}}
        else:
            result = predict(pdf_path.stem, text, second.result, qr.result,
                             SwitchedReader(reader, off) if off else reader, self.records, report, rules_off(off),
                             decider)
        emit_at("result", **{**result, "extraction": result["extraction"].model_dump(mode="json")})

    def ocr_boxes(self, pdf_path: Path) -> list | None:
        """The line boxes PP-OCRv6 left beside its text for this PDF, when it ran live."""
        path = self.second_ocr.out_dir / f"{pdf_path.stem}.boxes.json" if self.second_ocr else None
        return json.loads(path.read_text()) if path and path.exists() else None

    def second_text(self, pdf_path: Path) -> str | None:
        if self.second_ocr:
            return self.second_ocr.text(pdf_path)
        if self.second_text_dir:
            return cached_text(self.second_text_dir, pdf_path)
        return None


def shown_payloads(decoded: list[dict] | dict | None, teammate: bool) -> list[dict]:
    """The QR payloads in the page's shape; the teammate decoder gives one bill's fields or none."""
    if not teammate:
        return decoded or []
    fields = (decoded or {}).get("fields") or {}
    return [{"iban": fields.get("iban"), "amount": fields.get("total"), "currency": fields.get("currency")}] if fields else []


def cached_text(text_dir: Path, pdf_path: Path) -> str:
    path = text_dir / f"{pdf_path.stem}.txt"
    if not path.exists():
        raise ValueError(f"replay mode needs {path}: only invoices OCR'd before can be replayed")
    return path.read_text()


def page_boxes(pdf_path: Path, ocr_pages: list | None) -> list[list[dict]]:
    """Each page's printed lines with their boxes as fractions of the page: from the text layer when it is usable,
    else from PP-OCRv6's boxes; a page with neither has none, and the page shows no box."""
    pages = []
    with pymupdf.open(pdf_path) as document:
        for number, page in enumerate(document):
            if usable_text(page.get_text(sort=True).strip()):
                width, height = page.rect.width, page.rect.height
                pages.append([{"text": " ".join(span["text"] for span in line["spans"]).strip(),
                               "box": [round(line["bbox"][0] / width, 4), round(line["bbox"][1] / height, 4),
                                       round(line["bbox"][2] / width, 4), round(line["bbox"][3] / height, 4)]}
                              for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])])
            else:
                pages.append((ocr_pages[number] if ocr_pages and number < len(ocr_pages) else None) or [])
    return pages


def thumbnail(page: pymupdf.Page) -> str:
    image = page.get_pixmap(dpi=80).tobytes("jpeg", jpg_quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(image).decode()


def plain_lines(text: str) -> list[str]:
    """The OCR text's lines, table cells joined by a bar and other markup dropped; numbering kept."""
    lines = []
    for line in text.split("\n"):
        line = re.sub(r"</t[dh]>", " | ", line)
        line = unescape(re.sub(r"<[^>]+>|\*\*|^#+ ", " ", line))
        lines.append(" ".join(line.split()).strip(" |"))
    return lines


def as_json(stage: str, value: object, lines: list[str]) -> dict:
    if isinstance(value, InvoiceExtraction):
        return {"fields": field_rows(value, lines)}
    if stage == "checks":
        return {"hits": [asdict(hit) for hit in value]}
    return asdict(value)


def field_rows(extraction: InvoiceExtraction, lines: list[str]) -> list[dict]:
    """Each field's value and the OCR line that prints it (None when no line does)."""
    values = extraction.model_dump()
    rows = []
    for label, path in FIELDS:
        value = field_value(values, path)
        near = field_value(values, NEAR[path]) if path in NEAR else None
        line = printed_line(value, lines, near)
        rows.append({"label": label, "value": value, "line": line})
    return rows


def field_value(values: dict, path: str):
    for key in path.split("."):
        values = values[key]
    return values


def printed_line(value, lines: list[str], near=None) -> int | None:
    """The index of the first line that prints value, preferring one that also prints near."""
    if value is None or value == "" or isinstance(value, Country):
        return None
    matches = [index for index, line in enumerate(lines) if prints(value, line)]
    both = [index for index in matches if near and prints(near, lines[index])]
    return (both or matches or [None])[0]


def prints(value, line: str) -> bool:
    if isinstance(value, float):
        return is_printed_amount(value, line)
    if isinstance(value, date):
        return any(parse_date(found) == value for found in DATE_LIKE.findall(line))
    if value.isdigit() and len(value) <= 5:
        return re.search(rf"(?<!\d){value}(?!\d)", line) is not None
    return is_printed_code(value, line)


def sample_pdfs(samples_dir: Path | None) -> dict[str, Path]:
    """The sample PDFs by file name, sorted; none without a folder."""
    if samples_dir is None:
        return {}
    return {path.name: path for path in sorted(samples_dir.glob("*.pdf"))}


def handler_for(demo: Demo, samples: dict[str, Path]) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            sample = samples.get(self.path.removeprefix("/samples/"))
            preview = samples.get(self.path.removeprefix("/previews/"))
            if self.path == "/":
                self.send_body(PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/mode":
                self.send_body(json.dumps(demo.mode()).encode(), "application/json")
            elif self.path == "/samples":
                self.send_body(json.dumps(list(samples)).encode(), "application/json")
            elif self.path.startswith("/samples/") and sample:
                self.send_body(sample.read_bytes(), "application/pdf")
            elif self.path.startswith("/previews/") and preview:
                with pymupdf.open(preview) as document:
                    image = document[0].get_pixmap(dpi=40).tobytes("jpeg", jpg_quality=75)
                self.send_body(image, "image/jpeg")
            else:
                self.send_error(404)

        def do_POST(self):
            """The PDF is the body, its file name the X-Filename header, the Apertus model the optional X-Model header,
            the parts to switch off X-Off, the pipeline X-Pipeline and who decides X-Decision; the answer is server-sent events, which proxies pass on without buffering."""
            length = int(self.headers.get("Content-Length", 0))
            name = re.sub(r"[^\w.-]", "_", Path(self.headers.get("X-Filename", "invoice.pdf")).name)
            model = self.headers.get("X-Model") or demo.default_model
            try:
                off = parse_switches(self.headers.get("X-Off"))
                pipeline = parse_pipeline(self.headers.get("X-Pipeline"), off)
                decider = parse_decider(self.headers.get("X-Decision"))
            except ValueError as error:
                self.send_error(400, str(error))
                return
            if self.path != "/run" or not name.lower().endswith(".pdf") or not 0 < length <= MAX_PDF_BYTES:
                self.send_error(400, "POST /run with a PDF body and its X-Filename")
                return
            if pipeline == "aditya" and demo.teammate_records is None:
                self.send_error(400, "the teammate pipeline needs the gateway; this demo is offline")
                return
            if model not in demo.readers:
                self.send_error(400, f"X-Model must be one of {', '.join(demo.readers)}")
                return
            if not demo.busy.acquire(blocking=False):
                self.send_error(409, "another invoice is running")
                return
            pdf_path = demo.work_dir / "pdfs" / name
            try:
                pdf_path.parent.mkdir(parents=True, exist_ok=True)
                pdf_path.write_bytes(self.rfile.read(length))
            except OSError:
                demo.busy.release()
                raise
            events = queue.Queue()

            def run_then_release():
                """The run finishes and frees the demo even when the page goes away mid-stream."""
                try:
                    demo.run(pdf_path, events.put, model, off, pipeline, decider)
                finally:
                    demo.busy.release()

            threading.Thread(target=run_then_release, daemon=True).start()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            while True:
                event = events.get()
                self.wfile.write(f"data: {json.dumps(event, default=str, ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
                if event["stage"] == "done":
                    return

        def send_body(self, body: bytes, content_type: str):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


if __name__ == "__main__":
    main()
