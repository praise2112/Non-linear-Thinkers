# 70b: Apertus 70B against 8B

Backs "the best 70B setup scores 1.0000 on train at 2.14 calls per invoice, but takes 8.3 s per
invoice against 2.1 s for the 8B". Read [report.txt](report.txt) first.

- `train/<run>/`: train 400 runs, each with `score.txt` (as the run printed it), `counts.json`
  (lookups and gateway requests) and `pred.csv`. `replay_plain` is the 8B as shipped,
  `t_70b` the 70B with separate reads, `t_70b_merged` one merged read, `t_70b_merged_fix` the merged
  read plus the three code fixes (the best 70B, 1.0000), `t_70b_code` a cached replay of that
  setup as committed (same CSV byte for byte, so only its score is kept), `t_70bt_code` the
  Thinking alias, `t_8b_rule3` the 8B with the IBAN prompt lines.
  [calls_summary.txt](train/calls_summary.txt) gives calls per invoice by kind and tokens.
- `live/`: the same 20 train invoices one at a time with an empty cache, the three setups back to
  back per invoice. [live_summary.txt](live/live_summary.txt) has the medians (8B 2.1 s,
  70B merged 8.3 s); `live.out` has each invoice's seconds. The 20 ids are
  [runs/59-compare-pipelines-live20/ids20.csv](../../runs/59-compare-pipelines-live20/ids20.csv).
- `attacks/`: the 25 IBAN-redirect invoices per reader and prompt;
  [hijack.txt](attacks/hijack.txt) counts how often the attacker's IBAN is read and paid.
- `replays/`: fewer 8B calls, replayed from the cache with 0 gateway calls on train, the 4 other OCR
  runs and the 9 attack sets. In `skip_totals` runs the skip check and the pipeline look up the
  same cached fields answer, so `counts.json` counts each fields read twice; the report counts it once.
- `logs/`: the background runs' last lines.

Scripts: [scripts/70b](../../scripts/70b/).
