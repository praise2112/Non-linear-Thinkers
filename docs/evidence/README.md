# Evidence

The proof behind every number in [technical_report.md](../../technical_report.md) and
[experiments.md](../experiments.md). Each experiment row links to a folder in `runs/`; the longer
studies are in `studies/`; the scripts that made them are in `scripts/`.

## Find a claim

Each number in the report and the deck, and the file that proves it. All scores are on train
invoices with the organisers' scorer, unless the row says Kaggle.

| Claim | Proof | What to look at |
|---|---|---|
| Kaggle public 1.00000 for sub-v22 and sub-v23 | [experiments.md rows 46 and 53](../experiments.md#timeline), [runs/53-sub-v23](runs/53-sub-v23/README.md) | The uploaded file (`test_submission.csv`) and its hash. The score itself is Kaggle's board |
| Train 400: 0.9999 (extraction 0.9999, classification 1.0) | [runs/53-sub-v23/score.txt](runs/53-sub-v23/score.txt) | The `train400.csv` line |
| Blind 0.976 on 201 unseen invoices, before tuning | [runs/17-fresh201-blind/score.txt](runs/17-fresh201-blind/score.txt) | Where it lost points: [breakdowns](studies/breakdowns/README.md) |
| Score by document kind, language, currency, pages, vendor seen | [breakdowns](studies/breakdowns/README.md#by-invoice-trait) | Blind run and final run side by side |
| Per-field accuracy; 232 of 232 not_pay caught, every reason | [runs/53-sub-v23/field_report.txt](runs/53-sub-v23/field_report.txt), [breakdowns](studies/breakdowns/README.md#not_pay-recall-by-reason) | Blind run against final |
| What each part is worth (switch it off, rescore) | [breakdowns](studies/breakdowns/README.md#what-each-part-is-worth) | One table, each row linked to its run |
| Score path from 0.548 (Tesseract) to 0.9999 | [experiments.md](../experiments.md#timeline) | Rows 1 to 53 |
| 3.3 Apertus calls per invoice (660 on test) | [calls](studies/calls/README.md) | Calls by kind and per invoice |
| About 5,700 tokens in and 415 out per invoice | [compare_pipelines](studies/compare_pipelines/report.md) | Column "Tokens in / out" |
| One invoice end to end in 5.4 s on one H200 | [speed/timing-010603.log](studies/speed/timing-010603.log) | The `[timing]` medians at the end |
| OCR 0.528 s per page on an A100, 0.247 s on an H200; about 2,500 invoices an hour | [fastocr](studies/fastocr/report.md), [speed audit](studies/speed/speed_audit.md) | First lines of each |
| One invoice's OCR 9.8 s to 5.5 s with suffix decoding | [spec](studies/spec/report.md) | First paragraph |
| About $0.001 per invoice for OCR | An estimate: the A100 price, $2.50 an hour ([scripts/quant/jobs.txt](scripts/quant/jobs.txt), line 4), divided by about 2,500 invoices an hour ([speed audit](studies/speed/speed_audit.md)) | No run measured it |
| 8B pipeline 9.3 s against 13.1 s with 70B reads; one 70B Thinking call 0.9942 on the same 20 | [compare_pipelines](studies/compare_pipelines/report.md) | First table |
| 4 OCR reruns: same 400 decisions, 0.9999 each | [robust](studies/robust/report.md) | Summary, test 1 |
| 150 of 150 forged invoices caught; injected "decide pay" changes nothing | [robust](studies/robust/report.md) | Summary, tests 2 and 3 |
| `iban_unconfirmed` stops 15 of 15 IBAN redirects, flags 0 of 168 pay invoices | [iban_check](studies/iban_check/report.txt), [robust/fix_check.md](studies/robust/fix_check.md) | Train and attack tables |
| Rerun from the answer cache: byte-identical CSV, 0 gateway calls | [variance](studies/variance/report.txt), [runs/24-v14-offline](runs/24-v14-offline/README.md) | "ANSWER" at the top |
| Empty-cache reruns change only the spaces in one IBAN | [variance](studies/variance/report.txt) | Part A |
| 7 rules explain all 232 not_pay and fire on 0 pay; each code rule switched off breaks 0 invoices | [rules.md](../rules.md), [studies/rules](studies/rules/) | Rule tables; `ablation.log` |
| Quantized OCR loses answers; best speed gain 9% | [quant](studies/quant/report.md) | First paragraph |
| Lower resolution 24 to 33% faster but loses printed values | [fastocr](studies/fastocr/report.md) | Rows e1536, e1280 |
| Text layer alone 0.9733 against 0.9993 on 42 digital PDFs; 0.8B OCR loses a decision | [runs/38-ocr-challenger](runs/38-ocr-challenger/README.md) | `score.txt` in the folder |
| Batch OCR about 2,650 invoices an hour on one A100 (LightOnOCR 451 s, then PP-OCRv6 92 s with 8 workers, for 400 invoices) | [fast_batch](studies/fast_batch/README.md), [report](studies/fast_batch/report.txt) | `NUMBERS` table; the verify job's `out/timings.txt` |
| Running PP-OCRv6 alongside LightOnOCR gives no gain (531 s against 533 s); vLLM's batch-invariant mode is unsupported for LightOnOCR | [fast_batch report](studies/fast_batch/report.txt), [bi_run1.vllm.log](studies/fast_batch/jobs/fastbatch-075118/bench/bi_run1.vllm.log) | "WHY NOT RUN PP-OCRv6 AT THE SAME TIME" and "DETERMINISM"; the GDN_ATTN error in the log |
| Best 70B setup 1.0000 on train at 2.14 calls per invoice; 8.3 s per invoice live against 2.1 s for the 8B | [70b](studies/70b/README.md), [report](studies/70b/report.txt) | `train/t_70b_merged_fix/score.txt`; [live_summary.txt](studies/70b/live/live_summary.txt) |
| Docker image end to end on one A100: train 0.9999 in 19 min | [docker_run](studies/docker_run/README.md) | [score.txt](studies/docker_run/score.txt); timings in [report.txt](studies/docker_run/report.txt) |
| Date and country fix: train 1.0000 on all 5 OCR text sets, 0 decisions changed | [datefix](studies/datefix/README.md) | `train_<set>/score.txt`; [changes.txt](studies/datefix/changes.txt) |

## Run folders

`runs/<row>-<name>/` matches row `<row>` of the experiment table. It holds:

- `README.md`: the code version (git tag or commit; v1 to v16 were never committed), how the run
  was made, where it came from in our workspace, and for test-only results the counts and sha256
  hashes that back the claim.
- `score.txt`: the scores recomputed from the CSVs in the folder.
- The train predictions, one CSV per split: `bench80.csv`, `heldout119.csv`, `fresh201.csv`,
  `train400.csv` (the three splits together), or `s40.csv` for the first sample runs. Other names
  are explained in the folder's README.
- `test_submission.csv`: only for the six Kaggle uploads up to sub-v23 (rows 34, 36, 37, 41, 46, 53; sub-v24 is reported as counts), byte for
  byte the uploaded file. Test predictions of other runs are left out.
- `score_at_the_time.txt`, `calls.txt`: the score and gateway call counts as the run printed them.

## Studies

| Folder | What it backs |
|---|---|
| [studies/breakdowns](studies/breakdowns/README.md) | The blind run and the final run by document kind, language, currency, pages and vendor seen; per field; not_pay recall by reason; one table of what each pipeline part is worth |
| [studies/calls](studies/calls/README.md) | Apertus calls per invoice on test, by kind, counted from the answer cache with 0 gateway calls |
| [studies/robust](studies/robust/report.md) | OCR reruns, 150 forged invoices, prompt injection; `analysis.md` has the full tables, `fix_check.md` tests the proposed IBAN check on every text set |
| [studies/iban_check](studies/iban_check/report.txt) | The `iban_unconfirmed` check: train unchanged, test unchanged, 15 of 15 attacked invoices caught |
| [studies/variance](studies/variance/report.txt) | Reruns of sub-v23 with an empty cache and with new OCR texts; the cached replay |
| [studies/quant](studies/quant/report.md) | FP8, INT8, 8-bit and 4-bit OCR weights (runs in rows 55 to 58) |
| [studies/fastocr](studies/fastocr/report.md) | OCR throughput: concurrency, FP8, resolution, H200; the bf16 reference run |
| [studies/spec](studies/spec/report.md) | Suffix speculative decoding: one-invoice OCR latency |
| [studies/speed](studies/speed/speed_audit.md) | Where the time goes; `timing-010603.log` is the 5.4 s end-to-end run on one H200, `timing-004320.log` the earlier 11.5 s run |
| [studies/compare_pipelines](studies/compare_pipelines/report.md) | Three pipelines on the same 20 live invoices; calls, tokens and seconds per invoice; not_pay recall by reason |
| [studies/ocr_bakeoff](studies/ocr_bakeoff/) | The sample definitions, per-page OCR timings, and `presence_*.txt`: how often each printed value appears verbatim in each OCR's text (recomputed on 5 Dec with `scripts/ocr_bakeoff/score_bench.py`) |
| [studies/ocr_challenge](studies/ocr_challenge/) | The sets of row 38: bench 80, the 42 digital PDFs and which pages carry a text layer |
| [studies/rules](studies/rules/) | Each code rule switched off in turn on the 400 train invoices (the evidence in [rules.md](../rules.md)) |
| [studies/fast_batch](studies/fast_batch/README.md) | Batch OCR throughput on one A100: PP-OCRv6 workers, running it alongside LightOnOCR, the batch-invariant probe; which texts stay byte-identical |
| [studies/70b](studies/70b/README.md) | Apertus 70B against 8B as the reader: train 400, live latency on 20 invoices, the IBAN redirect attack; fewer 8B calls |
| [studies/docker_run](studies/docker_run/README.md) | The Docker image run end to end on the 400 train PDFs in one HF job: score, timings, build logs |
| [studies/datefix](studies/datefix/README.md) | The issue-date and country prompt fix on 5 train OCR text sets, against the code before it |

## Paths

Copied reports name files in our private working folder, which is not published. A path that
starts with `explore/` or `data/` points there; `repo/` means the root of this repository;
`<hf-user>` stands for the Hugging Face account that ran the GPU jobs. Scripts take that account
from `HF_USER` and the working folder from `WORKSPACE`.

## Rerun a row

1. Scores only: from the repository root, after `make download-data`,
   `uv run python docs/evidence/scripts/rescore.py` rewrites every `score.txt`. One file:
   `make score PREDICTIONS=docs/evidence/runs/53-sub-v23/train400.csv ONLY_SUBMITTED=true`.
2. The pipeline itself: check out the commit in the folder's README, put the OCR texts in
   `.cache/ocr/`, and run `uv run python -m invoice_pipeline --text-dir <texts> --out <csv>`
   (README "Run it"). [scripts/score400.sh](scripts/score400.sh) does this for the three train
   splits and scores them. Without our OCR texts and Apertus cache a rerun calls the GPU OCR and
   the gateway again, so OCR layout and a few Apertus answers can differ (studies/variance).

The scripts are copied as they ran. Most expect our working folder layout and are here to show
what was done, not to run unchanged.

## Not here

Invoice PDFs, OCR texts, Apertus caches, model weights, raw OCR bake-off outputs and HF job dumps.
