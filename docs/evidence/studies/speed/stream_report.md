# Streaming and kept OCR server (praise/stream, explore/wt_stream, uncommitted)

## What changed
- Kept server: `make ocr-server` starts LightOnOCR vLLM in its own container (`invoice-ocr`, host network, port 8017);
  `make predict-docker OCR_BASE_URL=http://127.0.0.1:8017/v1` reuses it; `make ocr-server-stop` frees the GPU.
  `python -m invoice_pipeline.ocr --serve` builds the same `vllm serve` command as the OCR step.
- Streaming: entry point runs `python -m invoice_pipeline.stream`. One thread runs both OCRs; each invoice goes to
  Apertus once both texts exist; log prints `<id>: <decision> after N s`; CSV and reasons written at the end in id order.
- PP-OCRv6 placement, decided from free GPU memory after vLLM is up: beside LightOn if 10 GB free (peak 9.7 GB with
  2 workers); else on GPU after LightOn when this run started the server; else CPU, 1 worker, 2 threads. CPU and GPU
  text match on 8 of 8 test invoices. On the 12 GB laptop it never fits beside vLLM.
- Refactor: per-invoice code moved unchanged from `__main__.py` to `predict.py`.

Files: stream.py 135 (new), predict.py 97 (new), tests/test_stream.py 38 (new), __main__.py +10/-73,
docker_predict.sh +7/-25, ocr.py +16/-5, Makefile +18/-2, README +14/-1. make test 129 pass, lint clean.

## Identical output
- All 200 test invoices on cached texts: submission.csv byte-identical to explore/out/runs/v21b_review/test.csv,
  reasons too; 0 gateway calls, 3.8 s.
- OCR server killed mid-run: waiting invoices became not_pay with the error as reason; run exited non-zero.
- Not proven on fresh GPU text (laptop LightOn text differs from HF text on 2 of 5 invoices anyway).

## Timings (RTX 4080 laptop)
| Measure | Value |
|---|---|
| Old sequential, 5 PDFs / 12 pages | LightOn 195 s, PP-OCRv6 9 s, Apertus 5 s; first decision ~210 s |
| Streamed cold, 8 PDFs / 16 pages, PP-OCRv6 CPU 4 threads | vLLM ready 63 s; decisions at 139, 156, 212 s; laptop shut down (heat) |
| Kept server start | 73 s, paid once |
| PP-OCRv6 alone, 16 pages | GPU 12.6 s, CPU 180 s |
| Warm per-invoice latency | not measured (heat guard stopped the run; CPU idled at 89-95 C) |

## Not tried
- Start Apertus on LightOn text alone, wait for PP-OCRv6 only at the spelling step.
- Totals read and extraction call in parallel inside predict (independent, cached per request).
- Cap PP-OCRv6 GPU memory with Paddle allocator flags to fit beside vLLM.
- vLLM priority scheduling; a watch-folder mode keeping Python and PP-OCRv6 loaded.
- fp8 KV cache or lower DPI (change OCR text; covered by the fast-ocr work).
