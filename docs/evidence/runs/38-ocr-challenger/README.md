# Row 38: ocr-challenger

Row in [docs/experiments.md](../../../experiments.md#timeline).

- Code: sub-v18 code (13ce617)
- Run: `explore/ocr_challenge/` ([scripts/ocr_challenge](../../scripts/ocr_challenge/)): `base4b` LightOn 4B, `l08` LightOn 0.8B, `layer` PDF text layer, `ppv6plain`/`ppv6rows` PP-OCRv6 alone, `cascade_*` 0.8B then 4B when flagged (simulated), `route` photos to 4B, the rest to 0.8B.
- Copied from our workspace: `explore/out/ocr_challenge/runs/`
- Note: `round1.txt` holds the scores as printed at the time; `route_vs_base.txt` lists what the router broke on train 400. Sets: [studies/ocr_challenge](../../studies/ocr_challenge/).

Scores recomputed with [scripts/rescore.py](../../scripts/rescore.py): [score.txt](score.txt).

Files:

- `base4b_bench80.csv`
- `base4b_digital42.csv`
- `base4b_train400.csv`
- `cascade_any_bench80.csv`
- `cascade_not_pay_bench80.csv`
- `l08_bench80.csv`
- `layer_digital42.csv`
- `ppv6plain_bench80.csv`
- `ppv6rows_bench80.csv`
- `round1.txt`
- `route_bench80.csv`
- `route_train400.csv`
- `route_vs_base.txt`
