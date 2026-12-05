# Row 54: deploy-concurrent-reads

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: e25d415
- Run: Cached replay of all 400 train invoices and test on the deploy code (`explore/cmp_live.sh`).
- Copied from our workspace: `explore/out/compare_pipelines/`, `explore/out/compare_pipelines/replay_v23/`
- Note: `budget_replay.txt` shows 0 gateway calls.
- Test check: `explore/out/compare_pipelines/replay_v23/test.csv` vs `explore/out/submissions/upload_sub-v23/submission.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 58c0a511e5098a9d vs 58c0a511e5098a9d.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `budget_replay.txt`
- `fresh201.csv`
- `heldout119.csv`
- `train400.csv`
