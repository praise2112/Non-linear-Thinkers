# Row 42: fastocr-a100-fp8

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: pipeline at a1c1f13 (tag `sub-v21`); the OCR job changes were uncommitted in branch praise/fast-ocr
- Run: OCR job on an A100 with FP8 weights (`explore/fastocr/`, [scripts/fastocr](../../scripts/fastocr/)).
- Copied from our workspace: `explore/out/fastocr/runs/fp8/`
- Note: Study report and the bf16 reference run: [studies/fastocr](../../studies/fastocr/report.md).

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `calls.txt`
- `score_at_the_time.txt`
- `train400.csv`
