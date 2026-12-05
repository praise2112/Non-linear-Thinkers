# Row 40: v20-simple

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: 8b581ad
- Run: `SECOND=1 explore/score400.sh <name>`: LightOn 4B texts plus the PP-OCRv6 second text
- Copied from our workspace: `explore/out/runs/v20_simple/`
- Test check: `explore/out/runs/v20_simple/test.csv` vs `explore/out/submissions/upload_sub-v18/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 16569d2303ab344b vs 16569d2303ab344b.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `train400.csv`
