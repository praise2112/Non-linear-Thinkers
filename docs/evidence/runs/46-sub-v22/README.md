# Row 46: sub-v22

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: tag `sub-v22` (22240f8)
- Run: `SECOND=1 explore/score400.sh <name>`: LightOn 4B texts plus the PP-OCRv6 second text
- Copied from our workspace: `explore/out/runs/v22_final/`, `explore/out/runs/v22b_zero_row/`, `explore/out/submissions/upload_sub-v22b/`
- Note: `test_submission.csv` is the file uploaded as sub-v22 (kept in our workspace as `upload_sub-v22b`).
- Test check: `explore/out/runs/v22_final/test.csv` vs `explore/out/submissions/upload_sub-v22b/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 58c0a511e5098a9d vs 58c0a511e5098a9d.
- Test check: `explore/out/runs/v22b_zero_row/test.csv` vs `explore/out/submissions/upload_sub-v22b/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 58c0a511e5098a9d vs 58c0a511e5098a9d.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `test_submission.csv`
- `train400.csv`
- `v22b_train400.csv`
