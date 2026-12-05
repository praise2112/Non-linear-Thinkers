# Faster, lighter LightOnOCR-3 4B: measured variants

Only one variant keeps the score: 64 invoices in flight plus three serving flags. It is 14%
faster per page on the A100 and still scores train400 0.9999, classification 1.0. Neither
quantized model gets faster on the A100. FP8 cuts weights from 8.6 to 5.3 GiB but loses 3
decisions (0.9916). Lower resolution is the biggest speed win (24-33%) but loses printed values.

Setup: one HF Job per run on a100-large, vLLM 0.34.0, OCR of the 400 train PDFs (803 pages).
Code in `explore/wt_fastocr` (branch praise/fast-ocr, uncommitted), scripts in
`explore/fastocr/`, outputs here.

- s/page: OCR seconds after the server is ready / 803. Server start adds 215-240 s.
- GPU mem: weights + KV cache used at peak (vLLM log).
- Texts changed: vs current best train texts. A fresh run of unchanged code changes 131 (noise).
- Presence: of 3789 printed scored values found in the text. Current best: 3769.
- train400: full pipeline on a1c1f13, `make score ONLY_SUBMITTED=true`.

| Variant | s/page | GPU mem (weights + KV) | Texts changed | Presence (lost/gained) | train400 (classification) | Apertus calls |
|---|---|---|---|---|---|---|
| base (fresh run) | 0.615 | 8.6 + 10.3 GiB | 131 | 3769 (0/0) | 0.9999 (1.0) | 144 |
| png1 (faster PNG encoding) | 0.610 | 8.6 + 10.3 | 119 | 3769 (0/0) | - | 0 |
| fp8 (`--quantization fp8`) | 0.643 | 5.3 + 9.6 | 297 | 3770 (0/1) | 0.9916 (0.9927) | 594 |
| w4a16 (AutoRound GPTQ, Apache-2.0) | 0.613 | 3.9 + 10.6 | 366 | 3770 (0/1) | not run | 0 |
| e1536 (longest edge 1536 px) | 0.465 | 8.6 + 6.8 | 385 | 3765 (6/2) | not run | 0 |
| e1280 (longest edge 1280 px) | 0.412 | 8.6 + 6.7 | 396 | 3758 (12/1) | not run | 0 |
| conc128 | 0.575 | 8.6 + 17.8 | 139 | 1 invoice failed | - | 0 |
| conc128_tuned | 0.543 | 8.6 + 17.6 | 114 | 1 invoice failed | - | 0 |
| fp8_conc128_tuned | 0.629 | 5.3 + 17.8 | 291 | 3769 (1/1) | - | 0 |
| conc64_tuned_nopool | 0.522 | 8.6 + 18.0 | 130 | 1 invoice failed | - | 0 |
| w4a16_conc64_tuned | 0.575 | 3.9 + 18.3 | 367 | 2 invoices failed | - | 0 |
| conc64_tuned_retry (recommended) | 0.528 | 8.6 + 19.0 | 116 | 3769 (0/0) | 0.9999 (1.0) | 96 |

Serving flags: `--no-enable-prefix-caching --mm-processor-cache-gb 0 --max-num-batched-tokens 16384`.
Full pass: 647 s vs 732 s for base.

## Findings

- The GPU was underfed: 32 invoices in flight ran 45-65 requests and about 15% of KV cache.
  The HTTP client capped requests at 100; cap removed. Above about 100 in flight the server
  sometimes drops a connection; one retry per page fixes it (0 failures).
- FP8 on A100 falls back to weight-only Marlin, 5% slower. Loses doc-0cf919e83d23,
  doc-10d557927779, doc-73999b1c583b through layout changes (a colon, a table turned to plain
  text, lost bold). `--quantization fp8` is deprecated in 0.34 (`fp8_per_tensor`).
- On Ada/Hopper (L4, L40S, RTX 4080, H100), FP8 runs native and is likely faster; the quality
  loss should carry over. On a 12 GB 4080 it frees about 3.2 GiB for `--max-num-seqs` above 4.
- W4A16 is smallest (3.9 GiB) at the same speed but changes more texts than FP8; not scored.
- Faster PNG encoding: no measurable gain.

## Worktree changes (uncommitted)

- `ocr.py`: `--vllm-args`, `--longest-edge`, no client connection cap, one retry per page on a
  dropped connection (tested).
- `ocr_hf_job.sh`: 64 in flight plus the 3 flags (measured without the Paddle install).
- 128 tests pass, lint clean.

## Not tried

- Cold start: about 90 s of server start is profiling and warm-up; keep or bake compile caches.
- Speculative decoding: no draft layer, no text prompt for n-gram.
- FP8 KV cache: only 8 of 32 layers keep KV.
- Rendering at target size directly; CUDA graphs / torch.compile for the vision encoder.

Apertus calls used: 834 (594 fp8, 144 base, 96 recommended).
