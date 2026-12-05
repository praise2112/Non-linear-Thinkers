# Row 28: ablate-e

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: none: versions v1 to v16 were never committed; the code exists only as these run outputs
- Run: `explore/ablate.sh E` on the v14 code ([scripts/ablate.sh](../../scripts/ablate.sh), [scripts/ablate.py](../../scripts/ablate.py)), diffed against v14
- Copied from our workspace: `explore/out/runs/ablate_E/`
- Test check: `explore/out/runs/ablate_E/test.csv` vs `explore/out/runs/v14/test.csv`: 200 invoices, 7 decisions differ, 32 invoices with any field different. sha256 bb81d92959489622 vs 2d44bc9fd99f03f6.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `train400.csv`
- `train400.diff.txt`
