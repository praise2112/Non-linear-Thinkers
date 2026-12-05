# Breakdowns: where the blind run lost points, and what each part is worth

Train only. Two runs, both already in this folder's evidence:

- **blind f201**: the v9 code on the 201 train invoices nobody had looked at, scored once before
  reading any error ([row 17](../../runs/17-fresh201-blind/)). Leaderboard 0.9761.
- **final**: sub-v23 on all 400 train invoices ([row 53](../../runs/53-sub-v23/)), shown on the same
  201 invoices (**final f201**) and on all 400 (**final t400**).

Scores use the organisers' scorer (`utils.metric.Scorer`, as `make score ONLY_SUBMITTED=true`).
Remade by [scripts/breakdowns/breakdowns.py](../../scripts/breakdowns/breakdowns.py) from
[invoices.csv](invoices.csv), which [scripts/breakdowns/invoices.py](../../scripts/breakdowns/invoices.py)
builds. Read the small groups with care: on 28 one-page invoices, one wrong decision moves the
score by about 0.05.

## Headline

- The blind run lost points on photos (0.9632) more than on scans (0.9805) or digital PDFs
  (0.9948). All 3 wrong decisions were on Italian invoices, 2 of them on one-page ones.
- Invoices from vendors absent from the tuning split (bench 80) scored 0.9675 blind, against
  0.9815 for vendors seen there. The final run scores 1.0000 on both groups of the 201.
- The 3 wrong blind decisions came from two general bugs, each fixed minutes later
  ([experiments.md](../../../experiments.md#timeline)). The totals re-read replaced what two
  not_pay invoices print (a wrong sum in one, a missing total in the other), so both were paid;
  fixed in row 18. An IBAN with OCR text glued to its end failed the checksum, so a pay invoice
  was held; fixed in row 20.
- Field misses in the blind run were mostly the issuer name (9 invoices, printed typos the OCR
  corrected; fixed by the second OCR, row 21) and the IBAN (6; 5 fixed by the IBAN re-ask and tail trim in row 20, 1 in row 18).
- The final run scores 1.0000 on every group of the 201. On all 400 its lowest group is the two
  4-page invoices (0.9923, one address part).

## By invoice trait

Each cell: leaderboard score (wrong decisions, fields scored below 1). Full numbers, with
extraction and classification apart, in [slices.csv](slices.csv).

| Trait | Value | f201 invoices | blind f201 | final f201 | t400 invoices | final t400 |
|---|---|---|---|---|---|---|
| all | all | 201 | 0.9761 (3, 21) | 1.0000 (0, 0) | 400 | 0.9999 (0, 2) |
| kind | digital PDF | 22 | 0.9948 (0, 1) | 1.0000 (0, 0) | 42 | 1.0000 (0, 0) |
| kind | flat scan | 113 | 0.9805 (1, 14) | 1.0000 (0, 0) | 197 | 0.9998 (0, 1) |
| kind | phone photo | 66 | 0.9632 (2, 6) | 1.0000 (0, 0) | 161 | 0.9999 (0, 1) |
| language | DE | 43 | 0.9919 (0, 3) | 1.0000 (0, 0) | 91 | 0.9996 (0, 1) |
| language | EN | 83 | 0.9925 (0, 8) | 1.0000 (0, 0) | 155 | 1.0000 (0, 0) |
| language | FR | 32 | 0.9887 (0, 4) | 1.0000 (0, 0) | 65 | 1.0000 (0, 0) |
| language | IT | 43 | 0.9187 (3, 6) | 1.0000 (0, 0) | 89 | 0.9998 (0, 1) |
| currency | CHF | 140 | 0.9803 (2, 12) | 1.0000 (0, 0) | 285 | 0.9999 (0, 1) |
| currency | EUR | 61 | 0.9657 (1, 9) | 1.0000 (0, 0) | 115 | 0.9999 (0, 1) |
| pages | 1 | 28 | 0.8936 (2, 3) | 1.0000 (0, 0) | 55 | 1.0000 (0, 0) |
| pages | 2 | 142 | 0.9850 (1, 14) | 1.0000 (0, 0) | 289 | 0.9999 (0, 1) |
| pages | 3 | 30 | 0.9913 (0, 4) | 1.0000 (0, 0) | 54 | 1.0000 (0, 0) |
| pages | 4 | 1 | 1.0000 (0, 0) | 1.0000 (0, 0) | 2 | 0.9923 (0, 1) |
| vendor in bench 80 | no | 116 | 0.9675 (2, 15) | 1.0000 (0, 0) | 181 | 0.9999 (0, 1) |
| vendor in bench 80 | yes | 85 | 0.9815 (1, 6) | 1.0000 (0, 0) | 219 | 0.9998 (0, 1) |

How each trait was set ([scripts/breakdowns/layouts.py](../../scripts/breakdowns/layouts.py),
[scripts/breakdowns/rule_checks.py](../../scripts/breakdowns/rule_checks.py), copied as they ran):

- **Kind**: digital when the PDF has a text layer; otherwise phone photo when the first page has a
  dark or coloured border (a page lying on a surface), else flat scan.
- **Language**: the language whose invoice words ("Rechnung", "facture", "fattura", "invoice" and
  similar) appear most often in the Tesseract text. Mixed-language invoices count once.
- **Currency** and **pages**: from the train answer and the PDF.
- **Vendor in bench 80**: the vendor (its id in `elsinore.sqlite`, else its printed UID, else its
  name) also issued an invoice in the tuning split. Every bench 80 invoice is "yes" by definition;
  none of them is in f201.

## Per field

Share of invoices where the field matches the train answer ([fields.csv](fields.csv)).

| Field | blind f201 | final f201 | final t400 |
|---|---|---|---|
| issuer.name | 0.9552 | 1.0000 | 1.0000 |
| payment.iban | 0.9701 | 1.0000 | 1.0000 |
| total | 0.9950 | 1.0000 | 1.0000 |
| issuer.address | 0.9950 | 1.0000 | 0.9995 |
| issued_on | 1.0000 | 1.0000 | 0.9975 |
| every other field | 1.0000 | 1.0000 | 1.0000 |

The address is scored as the mean of its five parts, so 0.9950 is five parts wrong across the 201.

## not_pay recall by reason

Caught / not_pay invoices with that reason ([notpay_recall.csv](notpay_recall.csv)). Reasons are
the record checks run on the true train fields; an invoice can have more than one; "other" means
none of the nine fired (wrong sums and similar). The last row is the pay side: pay invoices left
unheld.

| Reason | blind f201 | final f201 | final t400 |
|---|---|---|---|
| uid_unknown | 46/46 | 46/46 | 87/87 |
| blacklisted | 21/21 | 21/21 | 37/37 |
| already_paid | 15/15 | 15/15 | 31/31 |
| uid_missing | 14/14 | 14/14 | 29/29 |
| other | 13/14 | 14/14 | 25/25 |
| total_missing | 10/11 | 11/11 | 14/14 |
| iban_missing | 10/10 | 10/10 | 20/20 |
| iban_mismatch | 6/6 | 6/6 | 10/10 |
| iban_checksum | 5/5 | 5/5 | 10/10 |
| number_missing | 1/1 | 1/1 | 8/8 |
| pay (left unheld) | 80/81 | 81/81 | 168/168 |

## What each part is worth

Each pipeline part with the train score with and without it, from existing rows of
[experiments.md](../../../experiments.md#timeline); no new run. Scores are on train 400 unless the
cell says otherwise; `C` is the decision score when below 1.0. Rows 25 to 29 switch one part off
in the v14 code, whose train 400 score is 0.9992 ([row 23](../../runs/23-v14/)).

| Part | With it | Without it | Rows |
|---|---|---|---|
| Second OCR (PP-OCRv6 spelling) | 0.9992 (sub-v18); public 0.99707 | 0.9946; public 0.99592 | [36](../../runs/36-sub-v18/), [37](../../runs/37-sub-v19-nopaddle/) |
| QR check (`qr_mismatch`) | 0.9999 (sub-v23) | not measured as a switch-off; it fires on 0 of the 400 train invoices, so train would not move. Its worth shows under attack: it held the IBAN-redirect invoices whose QR code was intact | [53](../../runs/53-sub-v23/), [robust](../robust/report.md) |
| Totals read | 0.9992 | 0.9425 (C 0.9440), 26 decisions lost | [23](../../runs/23-v14/), [29](../../runs/29-ablate-f/) |
| Targeted re-asks | 0.9992 | 0.9675 (C 0.9792), 51 fields lost | [23](../../runs/23-v14/), [28](../../runs/28-ablate-e/) |
| Totals re-check (a 70B re-read at the time) | 0.9992 | 0.9932 (C 0.9940) | [23](../../runs/23-v14/), [27](../../runs/27-ablate-d/) |
| 70B second reader | 0.9992 at v14; 0.9999 at sub-v22 | no 70B at all at v14: 0.9918 (C 0.9940). Its jobs moved to the 8B: 0.9955 at first, 0.9999 after two fixes (sub-v23) | [25](../../runs/25-ablate-b/), [46](../../runs/46-sub-v22/), [47](../../runs/47-8bonly-r1/), [48](../../runs/48-8bonly-r2-r3/) |
| Apertus decision (against a code-only decision) | 0.9992 | code decides: 0.9992, the same answers | [26](../../runs/26-ablate-c/) |
| Separate fields and totals reads (against one merged read) | 0.9999 | merged: 0.9996 | [50](../../runs/50-lean-read/) |
| OCR in bf16 (against quantized weights) | 0.9999 (A100 and H200 bf16) | FP8 A100 0.9916 (C 0.9927); FP8 H200 0.9990; W8A16 0.9966 (C 0.9970); INT8 1.0000 on 100 invoices but 0.9808 on 2 risk invoices; W4A16 0.7115 on 4 risk invoices | [55](../../runs/55-quant-a100-bf16/), [51](../../runs/51-h200-bf16/), [42](../../runs/42-fastocr-a100-fp8/), [52](../../runs/52-h200-fp8/), [56](../../runs/56-quant-w8a16/), [57](../../runs/57-quant-int8/), [58](../../runs/58-quant-w4a16/) |
| OCR on digital PDFs (against the text layer only) | 0.9993 on the 42 digital invoices | text layer only: 0.9733 (C 0.9773) | [38](../../runs/38-ocr-challenger/) |
| LightOnOCR 4B (against the 0.8B) | bench 80 0.9981; train 400 0.9992 | 0.8B on bench 80: 0.9828 (C 0.9875); photos to 4B and the rest to 0.8B: train 400 0.9891 (C 0.9911) | [38](../../runs/38-ocr-challenger/), [22](../../runs/22-lighton08-bench/) |
