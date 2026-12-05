# Three invoice pipelines compared

Built 4 Dec 2026, 23:10 to 23:35, for the team talk. Three pipelines, each run from its own git worktree:

- **sub-v22** (tag `sub-v22`, 22240f8), the first public 1.00000. Apertus 8B reads fields and totals and decides; Apertus 70B re-asks the IBAN, re-reads totals whose sums fail, and steps in when the 8B answer is unreadable.
- **Aditya** (branch `origin/nemali-qr-architecture`, bbdba32), public 0.99984. One Apertus 70B Thinking call reads all fields and VAT rows; Swiss QR codes decoded from the PDF fill the payment fields; at most one targeted 70B re-read; code decides (any failed check means not_pay).
- **praise/deploy** (e25d415, same answers as sub-v23). Apertus 8B only; the fields read and the totals read run at the same time; 8B decides.

## Main table

"Live 20" is a live run on the same 20 train invoices for all three, one invoice at a time, each pipeline with a fresh empty Apertus cache, so every call went to the gateway. Latency covers the Apertus calls plus our code only: the OCR text (LightOnOCR, PP-OCRv6) and the QR decodes were precomputed. "Cached replay" re-runs the pipeline from the existing answer cache with 0 gateway calls. Characters stand in for tokens (the Apertus tokenizer is gated); the gateway also reports token counts, shown for the live runs. "Cold" keeps only the invoices where the pipeline sent its requests before the other one did (see "What to keep in mind").

| Pipeline                                 | Kaggle public   | Train 400 (make score)                            | Live 20 score                  | Who decides                                                                   | Apertus models at runtime                                            | Apertus calls per invoice by model (cached replay, live)   | Characters sent / received per invoice (cached replay, live)   | Tokens in / out per invoice (live 20, gateway usage)   | Seconds per invoice, median / p90 (live 20, one at a time)   | Seconds per invoice when sent first (cold), median / p90   | Median seconds per call: fields read / totals read / decision   | Fields below 1.0                                   | not_pay recall by reason                                                 | Test decisions same as sub-v22 upload (200)   | Gateway requests spent (live 20)   |
|:-----------------------------------------|:----------------|:--------------------------------------------------|:-------------------------------|:------------------------------------------------------------------------------|:---------------------------------------------------------------------|:-----------------------------------------------------------|:---------------------------------------------------------------|:-------------------------------------------------------|:-------------------------------------------------------------|:-----------------------------------------------------------|:----------------------------------------------------------------|:---------------------------------------------------|:-------------------------------------------------------------------------|:----------------------------------------------|:-----------------------------------|
| sub-v22 (22240f8)                        | 1.00000         | 0.9999 (extraction 0.9999, classification 1.0000) | 1.0000 (classification 1.0000) | Apertus 8B, given the code check results (70B if the 8B answer is unreadable) | 8B reads and decides; 70B for IBAN re-ask, totals re-read, fallbacks | train 400: 70B 0.08, 8B 3.13; live 20: 70B 0.15, 8B 3.15   | train 400: 14,942 / 811; live 20: 14,719 / 825                 | 5,643 / 416                                            | 13.1 / 40.7                                                  | 14.8 / 56.7 (n=10)                                         | 4.7 / 4.3 / 1.5                                                 | train 400: issued_on 0.9975, issuer.address 0.9995 | train 400: 232 of 232 not_pay invoices caught, every reason (10) at 100% | itself                                        | 66                                 |
| Aditya, nemali-qr-architecture (bbdba32) | 0.99984         | not measured (no cached answers, none reported)   | 0.9942 (classification 1.0000) | Code: any failed check means not_pay                                          | 70B Thinking only (QR codes fill payment fields)                     | train 400: n/a; live 20: 70B Thinking 1                    | train 400: n/a; live 20: 7,166 / 581                           | 2,678 / 291                                            | 5.6 / 7.5                                                    | 5.6 / 7.5 (n=20)                                           | 5.5 / none / none                                               | live 20 only: payment.reference 0.9500             | live 20 only: 10 of 10 not_pay invoices caught, every reason (6) at 100% | not available (no test CSV)                   | 20                                 |
| praise/deploy (e25d415, = sub-v23)       | 1.00000         | 0.9999 (extraction 0.9999, classification 1.0000) | 1.0000 (classification 1.0000) | Apertus 8B, given the code check results                                      | 8B only; fields and totals read at the same time                     | train 400: 8B 3.22; live 20: 8B 3.4                        | train 400: 14,983 / 810; live 20: 14,835 / 823                 | 5,686 / 415                                            | 9.3 / 22.0                                                   | 11.5 / 20.9 (n=10)                                         | 6.2 / 3.4 / 0.4                                                 | train 400: issued_on 0.9975, issuer.address 0.9995 | train 400: 232 of 232 not_pay invoices caught, every reason (10) at 100% | 200 of 200                                    | 68                                 |

## Seconds per call, by model and call kind (live 20, median)

| Pipeline                                 | Model        | Call kind       |   median seconds |   calls |
|:-----------------------------------------|:-------------|:----------------|-----------------:|--------:|
| sub-v22 (22240f8)                        | 70B          | IBAN re-ask     |              1.2 |       1 |
| sub-v22 (22240f8)                        | 70B          | totals read     |              8.2 |       2 |
| sub-v22 (22240f8)                        | 8B           | UID re-ask      |              6.4 |       1 |
| sub-v22 (22240f8)                        | 8B           | currency re-ask |              2.7 |       1 |
| sub-v22 (22240f8)                        | 8B           | decision        |              1.5 |      20 |
| sub-v22 (22240f8)                        | 8B           | fields read     |              4.7 |      20 |
| sub-v22 (22240f8)                        | 8B           | number re-ask   |              2   |       1 |
| sub-v22 (22240f8)                        | 8B           | totals read     |              4.3 |      20 |
| Aditya, nemali-qr-architecture (bbdba32) | 70B Thinking | fields read     |              5.5 |      20 |
| praise/deploy (e25d415, = sub-v23)       | 8B           | IBAN re-ask     |              0.5 |       2 |
| praise/deploy (e25d415, = sub-v23)       | 8B           | UID re-ask      |              1.4 |       1 |
| praise/deploy (e25d415, = sub-v23)       | 8B           | currency re-ask |              1.6 |       2 |
| praise/deploy (e25d415, = sub-v23)       | 8B           | decision        |              0.4 |      20 |
| praise/deploy (e25d415, = sub-v23)       | 8B           | fields read     |              6.2 |      20 |
| praise/deploy (e25d415, = sub-v23)       | 8B           | number re-ask   |              0.3 |       1 |
| praise/deploy (e25d415, = sub-v23)       | 8B           | totals read     |              3.4 |      22 |

## Per-field accuracy (share of invoices scored 1.0 on the field, misses in brackets)

Aditya's pipeline has no train 400 numbers: there are no cached 70B Thinking answers and his README reports none, so a full run would cost 400 or more live calls. Its column covers the live 20 only.

|                   | v22 train 400   | v22 live 20     | aditya live 20   | v23 train 400   | v23 live 20     |
|:------------------|:----------------|:----------------|:-----------------|:----------------|:----------------|
| currency          | 1.0000 (0 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 1.0000 (0 miss) | 1.0000 (0 miss) |
| due_on            | 1.0000 (0 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 1.0000 (0 miss) | 1.0000 (0 miss) |
| issued_on         | 0.9975 (1 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 0.9975 (1 miss) | 1.0000 (0 miss) |
| issuer.address    | 0.9995 (1 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 0.9995 (1 miss) | 1.0000 (0 miss) |
| issuer.name       | 1.0000 (0 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 1.0000 (0 miss) | 1.0000 (0 miss) |
| issuer.uid        | 1.0000 (0 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 1.0000 (0 miss) | 1.0000 (0 miss) |
| number            | 1.0000 (0 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 1.0000 (0 miss) | 1.0000 (0 miss) |
| payment.iban      | 1.0000 (0 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 1.0000 (0 miss) | 1.0000 (0 miss) |
| payment.reference | 1.0000 (0 miss) | 1.0000 (0 miss) | 0.9500 (1 miss)  | 1.0000 (0 miss) | 1.0000 (0 miss) |
| subtotal          | 1.0000 (0 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 1.0000 (0 miss) | 1.0000 (0 miss) |
| total             | 1.0000 (0 miss) | 1.0000 (0 miss) | 1.0000 (0 miss)  | 1.0000 (0 miss) | 1.0000 (0 miss) |

## not_pay recall by reason

Reasons come from `explore/out/rule_flags.csv`: the record checks run on the true train fields. An invoice can have more than one reason; "other" means not_pay with none of the nine flags (sums, dates, QR and similar). Cells show caught / not_pay invoices with that reason.

|                | v22 train 400   | v22 live 20   | aditya live 20   | v23 train 400   | v23 live 20   |
|:---------------|:----------------|:--------------|:-----------------|:----------------|:--------------|
| uid_missing    | 29/29           | 1/1           | 1/1              | 29/29           | 1/1           |
| uid_unknown    | 87/87           | 4/4           | 4/4              | 87/87           | 4/4           |
| number_missing | 8/8             | 1/1           | 1/1              | 8/8             | 1/1           |
| total_missing  | 14/14           |               |                  | 14/14           |               |
| iban_missing   | 20/20           | 2/2           | 2/2              | 20/20           | 2/2           |
| already_paid   | 31/31           |               |                  | 31/31           |               |
| blacklisted    | 37/37           | 3/3           | 3/3              | 37/37           | 3/3           |
| iban_mismatch  | 10/10           |               |                  | 10/10           |               |
| iban_checksum  | 10/10           |               |                  | 10/10           |               |
| other          | 25/25           | 2/2           | 2/2              | 25/25           | 2/2           |

## Decision agreement

Live 20: all three pipelines give the same decision on 20 of 20.

Live 20, v22 vs v23: 20 of 20 same.

Live 20, v22 vs aditya: 20 of 20 same.

Live 20, v23 vs aditya: 20 of 20 same.

Test 200, sub-v22 upload vs sub-v23 upload: 200 of 200 same decisions (byte-identical files). Aditya: no test CSV available.

Gateway requests: {'v22': 66, 'aditya': 20, 'v23': 68}, failed calls: {'v22': 0, 'aditya': 0, 'v23': 0}



The cached replay of sub-v22 on test matches the uploaded file (kept in upload_sub-v22b/) on all 200 decisions. upload_sub-v22/ holds a file that was never uploaded.

## The 20 invoices

Picked from `data/train.csv` with pandas `sample(10, random_state=2026)` per disposition: 10 pay, 10 not_pay; 12 flat scans, 7 photos, 1 digital. List: `ids20.csv`.

doc-09345f5587e4 doc-0ce75806c1ff doc-29cc9b7acf52 doc-386f84998cb9 doc-4d198efa267d doc-578130af5947 doc-81cc1b556cfc doc-89a17e34b80a doc-8ad44e86b2cc doc-9f99b582c663 doc-b42e03c88665 doc-baabee54ec40 doc-bfe324cb0799 doc-c2ed931db399 doc-d1c92f127511 doc-dcee9a60d616 doc-ddcc6b724100 doc-dea80f1ef516 doc-ea09f87329a1 doc-f6ba3958e24d

## Gateway calls spent

154 live gateway requests in total, under the 350 cap: sub-v22 66 (63 on 8B, 3 on 70B), Aditya 20 (70B Thinking), praise/deploy 68. No retries and no failed calls. The cached replays cost 0. The counter in `cmp_instrument.py` hooked the wrong HTTP class for the first 2 to 4 runs (11 requests); those came from the call log and were added to the budget file by hand. Aditya needed 1 call per invoice, so his sample stayed at 20.

## Commands

Worktrees (read-only use; `.env` copied from `repo/`; Aditya's `.env` sets `LLM_NAME=apertus-v1-5-70b-thinking`; `data` links to `../../data`):

```shell
cd repo
git worktree add --detach ../explore/wt_cmp_v22 sub-v22
git worktree add --detach ../explore/wt_cmp_aditya origin/nemali-qr-architecture
git worktree add --detach ../explore/wt_cmp_v23 e25d415
```

Train 400 and test 200, cached replay, 0 gateway calls (from the workspace root; `S=/tmp/claude-1000/s/623872998913/scratchpad`, `O=explore/out/compare_pipelines`, absolute paths in the real run):

```shell
uv run python explore/cmp_instrument.py explore/wt_cmp_v22 $O/replay_v22.calls.jsonl $O/budget_replay.txt 0 \
    $S/replay_wt.py explore/wt_cmp_v22 $O/replay_v22
uv run python explore/cmp_instrument.py explore/wt_cmp_v23 $O/replay_v23.calls.jsonl $O/budget_replay.txt 0 \
    $S/replay_wt.py explore/wt_cmp_v23 $O/replay_v23 qr=$S/qr_all
cd repo && make score PREDICTIONS=../$O/replay_v22/train400.csv ONLY_SUBMITTED=true   # and replay_v23
```

Live 20 (inputs gathered first, then one round-robin run: per invoice sub-v22 and praise/deploy alternate which goes first, Aditya runs third):

```shell
uv run --with zxing-cpp python explore/cmp_inputs.py $O/ids20.csv $O/inputs
explore/cmp_live.sh 350
cd repo && make score PREDICTIONS=../$O/live_<v22|aditya|v23>.csv ONLY_SUBMITTED=true
uv run python explore/cmp_report.py    # writes tables.md, table.html, timings.csv, calls.csv, summary.json
```

Each live run is `invoice_pipeline` with `--workers 1 --cache-dir $O/live_<name>/cache --ids <one invoice>`; sub-v22 also gets `--second-text-dir inputs/second`, praise/deploy `--second-text-dir inputs/second --qr-dir inputs/qr`, Aditya `--pdf-evidence --second-text-dir inputs/aditya_second`. `cmp_instrument.py` wraps the OpenAI chat call (latency, tokens, characters), the HTTP send (gateway count and cap) and `run_or_hold` (seconds per invoice).

## Files

- `timings.csv`: one row per pipeline and invoice: seconds end to end, decision, calls by model, characters, tokens.
- `calls.csv`: one row per live Apertus call: model, kind, format, seconds, characters, tokens.
- `table.html`: the main table as a plain HTML table for the explorer page.
- `live_*.csv`, `replay_*/train400.csv`, `replay_*/test.csv`: the predictions behind the scores.

## What to keep in mind

- **Order matters on the gateway.** sub-v22 and praise/deploy send identical requests (same prompts, same text) for the fields read, totals read and decision. Whichever ran second on an invoice was often faster (praise/deploy totals read: 1.2 s median when second vs 4.9 s when first; on doc-d1c92f127511 sub-v22 took 64.9 s, praise/deploy 2.1 s right after), which points to caching on the gateway side. The order alternated per invoice, so the medians are balanced, but the cold row is the cleaner comparison.
- **Gateway load moved.** Between 23:24 and 23:30 single 8B calls took 20 to 47 s on 4 invoices (doc-d1c92f127511, doc-dcee9a60d616, doc-ddcc6b724100, doc-ea09f87329a1), for both 8B pipelines. That sets their p90. Aditya's 70B Thinking calls stayed between 4.7 and 8.9 s.
- **70B Thinking did not think.** Its answers carry no reasoning text and 264 to 317 completion tokens, about the size of the JSON. With a strict JSON schema the model seems to answer straight away. So its 5.5 s per invoice is one 70B call without thinking.
- **Aditya's spelling input is rebuilt.** His pipeline wants a spelling transcript (native PDF text per page, else PP-OCRv6) plus QR sidecars. Built with his own `usable_text` and `decode_pdf`; for scanned pages it uses our existing PP-OCRv6 text. 19 of the 20 invoices are scans or photos, so 19 use PP-OCRv6 and 1 uses native PDF text.
- **Small sample.** 20 invoices, 10 not_pay, 13 not_pay reasons. All three gave the same decision on all 20.
