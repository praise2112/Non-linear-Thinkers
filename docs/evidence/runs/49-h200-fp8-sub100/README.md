# Row 49: h200-fp8-sub100

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: d09eb03 (the reference fix)
- Run: FP8 OCR on an H200, 100 train invoices (`sub100_ids.csv`).
- Copied from our workspace: `explore/out/fastocr/`, `explore/out/fastocr/runs/h200_ofp8_sub100/`, `explore/out/fastocr/runs/h200_ofp8_sub100_d09/`, `explore/out/quant/runs/best_sub100/`

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `sub100_bf16.csv`
- `sub100_bf16.score_at_the_time.txt`
- `sub100_fp8_after_fix.csv`
- `sub100_fp8_after_fix.score_at_the_time.txt`
- `sub100_fp8_before_fix.csv`
- `sub100_fp8_before_fix.score_at_the_time.txt`
- `sub100_ids.csv`
