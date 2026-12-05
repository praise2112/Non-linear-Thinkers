# Row 56: quant-w8a16

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: pipeline at deafb52 (on praise/best, just before `sub-v23`)
- Run: `SECOND=1 explore/score400.sh <name>`: LightOn 4B texts plus the PP-OCRv6 second text on texts from 8-bit-weight OCR
- Copied from our workspace: `explore/out/quant/runs/`, `explore/out/runs/quant_w8a16/`
- Note: See [studies/quant](../../studies/quant/report.md).

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `sub100_from400.csv`
- `train400.csv`
