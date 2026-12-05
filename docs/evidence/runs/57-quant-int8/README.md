# Row 57: quant-int8

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: pipeline at deafb52 (on praise/best, just before `sub-v23`)
- Run: INT8 W8A8 OCR (`explore/quant/`, [scripts/quant](../../scripts/quant/)) against bf16 on the same ids.
- Copied from our workspace: `explore/out/quant/`, `explore/out/quant/runs/a100_bf16_risk2/`, `explore/out/quant/runs/a100_bf16_sub100/`, `explore/out/quant/runs/int8_risk2/`, `explore/out/quant/runs/int8_risk3/`, `explore/out/quant/runs/int8_sub100/`
- Note: See [studies/quant](../../studies/quant/report.md).

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bf16_risk2.csv`
- `bf16_risk2.score_at_the_time.txt`
- `bf16_sub100.csv`
- `bf16_sub100.score_at_the_time.txt`
- `int8_risk2.csv`
- `int8_risk2.score_at_the_time.txt`
- `int8_risk3.calls.txt`
- `int8_sub100.csv`
- `int8_sub100.score_at_the_time.txt`
- `risk_ids.csv`
