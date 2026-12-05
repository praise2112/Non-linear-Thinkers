# Row 55: quant-a100-bf16

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: pipeline at deafb52 (on praise/best, just before `sub-v23`)
- Run: `SECOND=1 explore/score400.sh <name>`: LightOn 4B texts plus the PP-OCRv6 second text on a fresh A100 bf16 OCR run
- Copied from our workspace: `explore/out/runs/quant_a100_bf16/`
- Note: The reference for the quantization study: [studies/quant](../../studies/quant/report.md).

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `train400.csv`
