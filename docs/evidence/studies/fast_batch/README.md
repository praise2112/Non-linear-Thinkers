# fast_batch: batch OCR throughput

Backs "about 2,650 invoices an hour on one A100" and "running PP-OCRv6 alongside LightOnOCR gives
no gain; vLLM's batch-invariant mode refuses LightOnOCR". Read [report.txt](report.txt) first.

Two HF jobs on one A100-SXM4-80GB, all 400 train PDFs (803 pages), 0 gateway calls:

- `jobs/fastbatch-075118/`: the bench. [bench/timings.txt](jobs/fastbatch-075118/bench/timings.txt)
  holds each phase's start and length (PP-OCRv6 with 2, 4 and 8 workers, recognition batch 16,
  LightOnOCR alone, the batch-invariant probe). `out/` is `ocr_hf_job.sh` with PP-OCRv6 started
  alongside LightOnOCR: [out/timings.txt](jobs/fastbatch-075118/out/timings.txt) shows 675 s in all,
  2 workers on 14,426 MiB free. `smi.txt` is the GPU memory and use, sampled during the job.
- [bench/bi_run1.vllm.log](jobs/fastbatch-075118/bench/bi_run1.vllm.log): vLLM exits with
  "VLLM batch_invariant mode is not supported for GDN_ATTN".
- `jobs/fastverify-082335/`: the final `ocr_hf_job.sh` end to end.
  [out/timings.txt](jobs/fastverify-082335/out/timings.txt): LightOnOCR done at 585 s, PP-OCRv6 92 s
  with 8 workers, 677 s in all. The report's 2,650 an hour is 400 invoices in 451 + 92 s.
- [text_checks.txt](text_checks.txt): which OCR texts are byte-identical between runs, made by
  [scripts/fast_batch/text_checks.py](../../scripts/fast_batch/text_checks.py). The OCR texts
  themselves are not kept here.

The train 400 replay on these texts (0.9999) was checked against the robustness baseline CSV and
not saved separately. Scripts: [scripts/fast_batch](../../scripts/fast_batch/).
