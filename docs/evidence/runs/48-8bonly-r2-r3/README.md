# Row 48: 8bonly-r2-r3

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: d1433b9
- Run: `SECOND=1 explore/score400.sh <name>`: LightOn 4B texts plus the PP-OCRv6 second text, every 70B job on the 8B
- Copied from our workspace: `explore/out/runs/8bonly_r2/`, `explore/out/runs/8bonly_r3/`
- Test check: `explore/out/runs/8bonly_r3/test.csv` vs `explore/out/submissions/upload_sub-v22b/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 58c0a511e5098a9d vs 58c0a511e5098a9d.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `r3_train400.csv`
- `train400.csv`
