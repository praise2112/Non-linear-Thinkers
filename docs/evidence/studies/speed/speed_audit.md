# Speed audit: what is left to gain

Throughput has no headway worth taking: one A100 already does about 2,500 invoices per hour.
Single-invoice latency has about 3 to 5 seconds left out of an estimated 11 to 13, and all of it
sits in our own client and process start-up, where no change can alter an answer. The two models
set a floor of about 6 to 8 seconds that no safe setting moves.

Code references are to `explore/wt_deploy` unless a path says otherwise. vLLM references are to
the 0.34.0 source inside the local `vllm/vllm-openai:v0.34.0` image.

## New measurements

Taken on the laptop for this audit, with no HF job, no gateway call and no code edit.

- Client page preparation (`render_pages`, ocr.py:127-137), one thread, 24 train pages: 1.04 s per
  page. Render at 300 dpi 0.17 s, shrink 0.13 s, PNG encoding 0.71 s.
- PNG `compress_level=1` instead of the default 6: 0.24 s instead of 0.82 s per page, files 16%
  larger, decoded pixels identical on all 12 pages checked.
- Four threads prepare pages 2.2 times faster than one, so the Python lock holds part of the work.
- PP-OCRv6 cold start on the RTX 4080: import 1.3 s, model load 4.0 s, first page 1.4 s, then 0.5
  to 0.7 s per page.
- Container start 0.5 s; with the pipeline imports 1.3 s (GPU hook not included).
- From the job logs: a page costs 2,970 prompt tokens and about 1,000 generated tokens (p90 1,520).
  32% of the OCR characters are HTML table tags and 16% are indentation.
- From `out/runs/lean_read/latency.jsonl` (30 live calls): Apertus 8B time = 0.03 s + 5.8 ms per
  output token + 0.04 ms per input token. Input length is almost free; output length is the cost.
- No page reached the 5,000-token cap in three full train runs (0 "cut at" lines in 3 x 803 pages).

## Where the time goes

### Single invoice (2-page scan, H200, kept server, praise/stream path)

| Stage | Seconds | Basis |
|---|---|---|
| Container start, imports, records | about 2 | measured 1.3 s locally without the GPU hook |
| Page preparation, pages one after another, before any request | 1.5 to 2.1 | measured 1.04 s/page on the laptop |
| LightOnOCR decode of the longest page | 4 to 6 | estimate: 1,000 to 1,500 tokens at 200 to 300 tokens/s |
| PP-OCRv6, in parallel with LightOnOCR | about 7.5 cold, 1.2 warm | measured on the 4080 |
| Apertus: two reads in parallel, re-asks, decision | 2.0 to 2.3 | reads measured (1.53 s, 0.93 s), decision estimated |
| Total | 11 to 13 | estimate |

Not measured: a warm single invoice end to end, on any GPU. The closest number is the H200 job with
one 2-page PDF, 7 to 9 s from server ready to exit, which includes first-request warm-up and server
shutdown. Single-stream decode speed and the decision call's latency are also unmeasured.

### Throughput (400 train invoices, 803 pages)

- A100, tuned: 0.528 s/page, about 1.06 s per invoice, plus PP-OCRv6 at 0.35 s per invoice: about
  2,500 invoices per hour. The GPU is the limit: 54 to 123 requests running in every steady log window.
  About half the GPU time is prefill of the 2,970 image tokens per page, half is decode.
- H200: 0.247 s/page, about 7,000 invoices per hour for LightOnOCR alone. Here the GPU is underfed:
  running requests swing between 129 and 7, and 6 of 18 log windows show fewer than 24. The peak
  windows imply about 0.20 s/page if the GPU stayed fed.
- Apertus at 8 workers: 0.31 s per invoice, about 11,000 per hour, gateway limit unknown.
- VRAM: weights 8.6 GiB, activations 3.4, CUDA graphs 0.9, KV cache about 20 GiB at 64 invoices in
  flight, so about 33 GiB at full rate. It runs on a 12 GB card with `--max-num-seqs 4`
  (README.md:142). PP-OCRv6 peaks at 9.7 GB with 2 GPU workers.
- Not measured: L4 and L40S (the job folders hold no output), and the Docker path on a large GPU.

## Levers for single-invoice latency

| # | Lever | Expected gain | Can change answers | Effort |
|---|---|---|---|---|
| 1 | Prepare each page in its own process and send it as soon as it is ready; write PNG at `compress_level=1`. Today every page is prepared before the first request (ocr.py:118) at level 6 (ocr.py:135) | 1 to 1.5 s on 2 pages, 2 to 2.5 s on 3 | No, pixels identical | about 10 lines |
| 2 | Keep PP-OCRv6 and the pipeline process loaded between PDFs. Today each run loads Paddle in every pool worker, even for a PDF with a text layer (second_ocr.py:42) | about 2 s always, up to 5 s more when PP-OCRv6 finishes last | No | 80 to 100 lines |
| 3 | Start the two Apertus reads on the LightOnOCR text alone; the second text is first used at `__main__.py:82-85`, but `wt_stream` stream.py:126 waits for both | up to 1.5 s, only when PP-OCRv6 finishes last; nothing once lever 2 is in | No | about 15 lines |
| 4 | Send one invoice of 1, 2 and 3 pages through the kept server before going on stage; the first request pays kernel compilation | removes a one-off stall of unknown size | No | none |
| 5 | Show the OCR text, then the fields, then the decision as each arrives | perceived only | No | UI |
| 6 | Speculative decoding with `ngram` or `suffix` on the demo server (config/speculative.py:90-97). Both match against tokens already generated, and half the output is repeated table markup, so the missing text prompt does not rule them out | maybe 1.5 to 2.5 s of the decode | Yes: needs a 400 rescore; support for this model's hybrid layers unverified | one test job, about $1 and 100 to 150 Apertus calls |

Pymupdf documents are not safe to share between threads, so lever 1 opens the PDF inside each
page task.

## Levers for throughput

| # | Lever | Expected gain | Can change answers | Effort |
|---|---|---|---|---|
| 1 | Let the Docker path set invoices in flight. docker_predict.sh:16 and Makefile:51 run the default 8 (ocr.py:42) and no serving flags; the HF job uses 64 plus three flags (ocr_hf_job.sh:32-33) | unmeasured; 32 in flight without the flags was already 14% slower | No | one variable |
| 2 | Latency lever 1, which also lifts the client limit | H200 only, up to about 18% (0.247 to about 0.20 s/page); none on A100 | No | same change |
| 3 | `--renderer-num-workers 4`: vLLM decodes and preprocesses images on one thread by default (config/model.py:430), and PNG decode alone is 0.09 s/page | H200 only, part of the same 18% | No | one flag |
| 4 | Apertus `--workers 16` (`__main__.py:49`) | matters only on H200 with streaming, if the gateway allows it | No | one flag |

"Faster PNG encoding: no gain" was measured on the A100, where the GPU is the limit. It does not
carry over to the H200 or to a single invoice, where the client is.

## Considered, no headway

- `max_tokens` per page is a cap that no train page reaches. Lowering it only cuts dense pages.
- CUDA graphs are already on (the log shows 51 piecewise and 51 full graphs captured).
  `--enforce-eager` belongs on the laptop only.
- Chunked prefill is on at 16,384. `max-num-seqs` is not the limit (0 waiting, up to 129 running).
  Async scheduling defaults to automatic (config/scheduler.py:246).
- CUDA graphs for the vision encoder exist but are off (config/compilation.py:609). They change how
  images are batched, so they need a rescore, and the encoder's share of the time is unknown.
- Rendering at the target size changes the pixels and needs a rescore. It only saves client CPU,
  which latency lever 1 removes without touching the pixels.
- Page requests inside one invoice already run in parallel (ocr.py:119-120).
- Apertus: a shared prompt prefix would save at most 0.1 s per call even on our own vLLM, because
  3,000 input tokens cost 0.12 s. The `max_tokens` values are caps. Streaming changes what the UI
  shows, not when the answer ends. Shorter JSON output means a prompt change and a rescore for at
  most 0.5 s. Re-asks cost 0.1 to 0.2 s on 0.3 calls per invoice.
- Docker image start is 0.5 s.
- PP-OCRv6 already overlaps LightOnOCR in praise/stream when 10 GB of GPU memory is free. The QR
  decode costs about 0.2 s per page.

## Verdict

Throughput: no. 1,000 documents per hour is met 2.5 times over on one A100 and more on the H200.
Only throughput lever 1 is worth its one line, so the Docker command matches the measured numbers.

Latency: yes, about 3 to 5 s of 11 to 13, from levers 1 to 3. The rest is OCR decode (half of it
table markup) and Apertus output tokens.

One thing tomorrow morning: latency lever 1, on the branch the demo will run. It is about 10
lines, cannot change the pixels the model sees, and needs `make test` instead of a rescore. Then
time one warm 2-page invoice on the H200 with a timestamp per stage, because that number does not
exist yet and the demo claim rests on it.

A precondition: praise/stream is uncommitted on top of a1c1f13, so it lacks the QR check, the
parallel reads and the 8B-only flow of praise/deploy. Without its kept server, the Docker entry
point starts vLLM on every run (docker_predict.sh:16), which costs 98 to 224 s.
