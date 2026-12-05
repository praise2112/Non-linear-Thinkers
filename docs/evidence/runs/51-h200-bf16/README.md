# Row 51: h200-bf16

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: c62fcef
- Run: `SECOND=1 explore/score400.sh <name>`: LightOn 4B texts plus the PP-OCRv6 second text on texts from an H200 bf16 OCR job
- Copied from our workspace: `explore/out/runs/h200_bf16_d09/`

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `train400.csv`
