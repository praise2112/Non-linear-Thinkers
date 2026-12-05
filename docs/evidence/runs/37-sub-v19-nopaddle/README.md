# Row 37: sub-v19-nopaddle

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: tag `sub-v19-nopaddle` (0d17809)
- Run: `explore/score400.sh <name>` (copy in [scripts/score400.sh](../../scripts/score400.sh)) without `SECOND=1`: no second text
- Copied from our workspace: `explore/out/runs/v18_nopaddle/`, `explore/out/submissions/upload_nopaddle/`
- Note: `test_submission.csv` is the file uploaded to Kaggle.
- Test check: `explore/out/runs/v18_nopaddle/test.csv` vs `explore/out/submissions/upload_nopaddle/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 38dc960319f3c45a vs 38dc960319f3c45a.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `test_submission.csv`
- `train400.csv`
