# Row 24: v14-offline

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: none: versions v1 to v16 were never committed; the code exists only as these run outputs
- Run: v14 code on test with a dead gateway URL, answers from the on-disk cache only.
- Note: Test predictions are not published (not a Kaggle upload); the proof is the two hashes below.
- Test check: `explore/out/runs/v14_offline/test.csv` vs `explore/out/runs/v14/test.csv`: 200 invoices, 0 decisions differ, 0 invoices with any field different, files byte-identical. sha256 2d44bc9fd99f03f6 vs 2d44bc9fd99f03f6.

Files:

