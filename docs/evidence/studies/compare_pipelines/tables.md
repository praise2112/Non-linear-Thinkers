| Pipeline                                 | Kaggle public   | Train 400 (make score)                            | Live 20 score                  | Who decides                                                                   | Apertus models at runtime                                            | Apertus calls per invoice by model (cached replay, live)   | Characters sent / received per invoice (cached replay, live)   | Tokens in / out per invoice (live 20, gateway usage)   | Seconds per invoice, median / p90 (live 20, one at a time)   | Seconds per invoice when sent first (cold), median / p90   | Median seconds per call: fields read / totals read / decision   | Fields below 1.0                                   | not_pay recall by reason                                                 | Test decisions same as sub-v22 upload (200)   | Gateway requests spent (live 20)   |
|:-----------------------------------------|:----------------|:--------------------------------------------------|:-------------------------------|:------------------------------------------------------------------------------|:---------------------------------------------------------------------|:-----------------------------------------------------------|:---------------------------------------------------------------|:-------------------------------------------------------|:-------------------------------------------------------------|:-----------------------------------------------------------|:----------------------------------------------------------------|:---------------------------------------------------|:-------------------------------------------------------------------------|:----------------------------------------------|:-----------------------------------|
| sub-v22 (22240f8)                        | 1.00000         | 0.9999 (extraction 0.9999, classification 1.0000) | 1.0000 (classification 1.0000) | Apertus 8B, given the code check results (70B if the 8B answer is unreadable) | 8B reads and decides; 70B for IBAN re-ask, totals re-read, fallbacks | train 400: 70B 0.08, 8B 3.13; live 20: 70B 0.15, 8B 3.15   | train 400: 14,942 / 811; live 20: 14,719 / 825                 | 5,643 / 416                                            | 13.1 / 40.7                                                  | 14.8 / 56.7 (n=10)                                         | 4.7 / 4.3 / 1.5                                                 | train 400: issued_on 0.9975, issuer.address 0.9995 | train 400: 232 of 232 not_pay invoices caught, every reason (10) at 100% | itself                                        | 66                                 |
| Aditya, nemali-qr-architecture (bbdba32) | 0.99984         | not measured (no cached answers, none reported)   | 0.9942 (classification 1.0000) | Code: any failed check means not_pay                                          | 70B Thinking only (QR codes fill payment fields)                     | train 400: n/a; live 20: 70B Thinking 1                    | train 400: n/a; live 20: 7,166 / 581                           | 2,678 / 291                                            | 5.6 / 7.5                                                    | 5.6 / 7.5 (n=20)                                           | 5.5 / none / none                                               | live 20 only: payment.reference 0.9500             | live 20 only: 10 of 10 not_pay invoices caught, every reason (6) at 100% | not available (no test CSV)                   | 20                                 |
| praise/deploy (e25d415, = sub-v23)       | 1.00000         | 0.9999 (extraction 0.9999, classification 1.0000) | 1.0000 (classification 1.0000) | Apertus 8B, given the code check results                                      | 8B only; fields and totals read at the same time                     | train 400: 8B 3.22; live 20: 8B 3.4                        | train 400: 14,983 / 810; live 20: 14,835 / 823                 | 5,686 / 415                                            | 9.3 / 22.0                                                   | 11.5 / 20.9 (n=10)                                         | 6.2 / 3.4 / 0.4                                                 | train 400: issued_on 0.9975, issuer.address 0.9995 | train 400: 232 of 232 not_pay invoices caught, every reason (10) at 100% | 199 of 200                                    | 68                                 |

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

Live 20: all three pipelines give the same decision on 20 of 20.
Live 20, v22 vs v23: 20 of 20 same.
Live 20, v22 vs aditya: 20 of 20 same.
Live 20, v23 vs aditya: 20 of 20 same.
Test 200, sub-v22 upload vs sub-v23 upload: 199 of 200 same decisions. Aditya: no test CSV available.
Gateway requests: {'v22': 66, 'aditya': 20, 'v23': 68}, failed calls: {'v22': 0, 'aditya': 0, 'v23': 0}
