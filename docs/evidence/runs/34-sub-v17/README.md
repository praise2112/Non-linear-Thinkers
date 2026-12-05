# Row 34: sub-v17

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: tag `sub-v17` (00c1749)
- Run: `SECOND=1 explore/score400.sh <name>`: LightOn 4B texts plus the PP-OCRv6 second text; `repo_path_train400.csv` is the same code on the texts of row 33
- Copied from our workspace: `explore/out/runs/repo_path_train_v17/`, `explore/out/runs/v17_number/`, `explore/out/submissions/upload_sub-v17/`
- Note: `test_submission.csv` is the file uploaded to Kaggle.
- Test check: `explore/out/runs/v17_number/test.csv` vs `explore/out/submissions/upload_sub-v17/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 268dc1972d50ee18 vs 268dc1972d50ee18.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `repo_path_train400.csv`
- `test_submission.csv`
- `train400.csv`
