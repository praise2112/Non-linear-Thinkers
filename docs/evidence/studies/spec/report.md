# Speculative decoding for LightOnOCR-3 4B

Verdict: keep. Suffix speculation makes a single invoice 44% faster (median 9.8 s to 5.5 s on the
A100). Throughput stays the same, every printed value is still found, and the 400-invoice train
score is unchanged (0.9999, classification 1.0).

## Method and settings

- vLLM 0.34.0 image, a100-large, the praise/deploy OCR client at 4e9cd9a plus a timing print per
  page and per invoice (worktree explore/wt_spec, uncommitted).
- Flag: --speculative-config '{"method":"suffix","num_speculative_tokens":8}'. Suffix decoding
  guesses the next tokens by finding the text generated so far elsewhere in the same answer, or in
  answers the server already finished. The model then checks up to 8 guesses in one step. At
  temperature 0 it keeps only the tokens it would have produced anyway.
- Why suffix and not ngram: suffix does everything ngram does, matches variable-length runs, and
  also matches against earlier invoices, which repeat a lot of table markup.
- Hybrid-layer check, done before spending, in the vLLM source in the image. The model is Qwen3.5
  (18 linear-attention and 6 full-attention layers). Its linear-attention layer takes the number
  of speculative tokens and has a kernel for checking guesses. Nothing rejects suffix for hybrid
  or image models. The job log confirms it: "GDN spec decode kernel: cuda".
- All servers ran the production flags (--no-enable-prefix-caching --mm-processor-cache-gb 0
  --max-num-batched-tokens 16384).
- Latency: 20 random train invoices (seed 0; 15 with 2 pages, 3 with 1, 2 with 3), sent one at a
  time (--workers 1) to a warm server, after one other warm-up invoice.
- Throughput: all 400 train PDFs (803 pages) at --workers 64, on the same speculation server right
  after its latency run.

## Cost

| Job | Time | Cost |
|---|---|---|
| 6b1343055f905d9800578808, cancelled (a script bug left the baseline server running, so the speculation server never started) | 7.9 min | $0.33 |
| 6b1345475f905d9800578f74, completed | 17.7 min | $0.74 |
| Total HF | | $1.06 |

Apertus: 62 gateway calls for the rescore (57 on 8B, 5 on 70B).

## Single-invoice latency (A100, 20 invoices, one at a time)

| | Without | With suffix | Change |
|---|---|---|---|
| Seconds per invoice, median | 9.81 | 5.51 | -44% |
| Seconds per invoice, p90 | 14.34 | 6.74 | -53% |
| Seconds per page request, median | 7.59 | 4.13 | -46% |
| Seconds per page request, p90 | 12.27 | 5.67 | -54% |
| Invoice seconds / its pages, median | 5.58 | 2.76 | -51% |
| Invoice seconds / its pages, p90 | 7.10 | 4.79 | -33% |
| Output tokens per second, one page request | 125 | 246 | x2.0 |
| Whole 20-invoice run | 212 s | 111 s | -48% |

Pages of one invoice run in parallel, so a page request's time is its own wall time. One stream
writes only 125 tokens per second and a page is about 1,000 tokens, so output tokens are nearly
all of a single invoice's time. In the latency run each step accepted 2.78 tokens on average (22%
of guesses). Over the 400 run, with more finished answers to match against, it accepted 3.84.

## Throughput (400 train PDFs, 803 pages, 64 in flight)

0.527 s per page after the server is ready (423 s), against the 0.528 s baseline from the earlier
A100 job (conc64_tuned_retry). No change: at 64 in flight the GPU is already busy, so checking
guesses costs about what it saves. All 400 texts came back, none cut at the token limit. Server
start took 93 s with speculation and 132 s without, but the baseline was the first start in a
fresh container, so this is not a fair comparison.

Caveat: the 21 latency and warm-up invoices were already in the server's match memory before the
400 run. Even if their pages (about 5%) had taken no time at all, throughput would be overstated
by at most about 5%, and the measured number equals the baseline anyway.

## Quality

- Printed-value presence (explore/fastocr/compare.py): 3769 of 3789, 0 lost, 0 gained. Same as
  the baseline.
- 135 of 400 texts differ from the best texts. A fresh baseline run differs in 131, the
  conc64_tuned_retry run in 116. In the latency set, 6 of 20 texts differ from the run without
  speculation, all in layout markup (a heading as <strong>, attribute order, a dropped image tag).
  That is the usual run-to-run noise.
- Full pipeline at deafb52 on the 400 texts, run the same way as the quantization test, with the
  same PP-OCRv6 texts:

| Set | Extraction | Classification | Leaderboard |
|---|---|---|---|
| bench80 | 1.0000 | 1.0000 | 1.0000 |
| heldout119 | 0.9995 | 1.0000 | 0.9995 |
| fresh201 | 1.0000 | 1.0000 | 1.0000 |
| train400 | 0.9999 | 1.0000 | 0.9999 |

Identical to the baseline (score400_a100_bf16.log). No invoice hit a pipeline error.

## Verdict

Keep. One serving flag halves single-invoice OCR time on the A100, at no cost in throughput or
score. To ship it, add the flag to SERVE_ARGS in ocr.py (it then reaches the HF job and the Docker
path) and run make test. Not tried: other num_speculative_tokens values, ngram, the H200. The H200
decodes faster per stream, so the gain in seconds there will be smaller. Warm the demo server with
a few invoices first: matching against earlier answers raised the tokens accepted per step from
2.8 to 3.8.

## Files

- Scripts: explore/spec/ (launch.sh starts the job, spec_job.sh runs inside it, summarize.py
  prints the tables, capped_pipeline.py runs the pipeline with a gateway-call cap or as a dry run
  that counts cache misses).
- Job output: explore/out/spec/dl/jobs/spec-235708/out/ (spec400/ holds the 400 texts).
  Rescore: explore/out/spec/score400/.
