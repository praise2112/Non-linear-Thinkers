# Row 53: sub-v23

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: tag `sub-v23` (ff4dec6)
- Run: `SECOND=1 explore/score400.sh <name>`: LightOn 4B texts plus the PP-OCRv6 second text
- Copied from our workspace: `explore/out/runs/v23_qr/`, `explore/out/submissions/upload_sub-v23/`
- Note: `test_submission.csv` is the file uploaded to Kaggle. `field_report.txt` is per-field accuracy on train 400 ([scripts/field_report.py](../../scripts/field_report.py), printed at 4 decimals).
- Test check: `explore/out/runs/v23_qr/test.csv` vs `explore/out/submissions/upload_sub-v23/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 58c0a511e5098a9d vs 58c0a511e5098a9d.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `field_report.txt`
- `fresh201.csv`
- `heldout119.csv`
- `test_submission.csv`
- `train400.csv`
