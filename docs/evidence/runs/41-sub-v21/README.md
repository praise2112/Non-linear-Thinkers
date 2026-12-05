# Row 41: sub-v21

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: tag `sub-v21` (a1c1f13)
- Run: `SECOND=1 explore/score400.sh <name>`: LightOn 4B texts plus the PP-OCRv6 second text; `review_train400.csv` is the rerun after the code review fixes
- Copied from our workspace: `explore/out/runs/v21_fixes/`, `explore/out/runs/v21b_review/`, `explore/out/submissions/upload_sub-v21/`
- Note: `test_submission.csv` is the file uploaded to Kaggle.
- Test check: `explore/out/runs/v21_fixes/test.csv` vs `explore/out/submissions/upload_sub-v21/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 33cbbd7cfb21222e vs 33cbbd7cfb21222e.
- Test check: `explore/out/runs/v21b_review/test.csv` vs `explore/out/submissions/upload_sub-v21/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 33cbbd7cfb21222e vs 33cbbd7cfb21222e.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `review_train400.csv`
- `test_submission.csv`
- `train400.csv`
