# Row 50: lean-read

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: 64d3e4a branch praise/lean-read
- Run: One merged 8B read for fields and totals (`run_sets.sh`, [scripts/lean_read](../../scripts/lean_read/)).
- Copied from our workspace: `explore/out/runs/lean_read/`, `explore/out/runs/lean_read/train400/`
- Note: `latency.jsonl` holds the 30 live call timings the speed audit fits.

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `bench80.csv`
- `fresh201.csv`
- `heldout119.csv`
- `latency.jsonl`
- `train400.csv`
