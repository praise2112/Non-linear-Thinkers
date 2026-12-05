# datefix: issue-date and country prompt fix

Backs "the date and country fix scores 1.0000 on train on all 5 OCR text sets, with 0 decisions
changed". Read [report.txt](report.txt) first.

- `train_<set>/`: train 400 on each OCR text set (`baseline` is the sub-v23 LightOn texts; the
  others are the four OCR reruns of [robust](../robust/report.md)). `pred.csv`, `score.txt`
  recomputed with the organisers' scorer, `score_at_the_time.txt` as the run printed it.
  `train_<set>.log` has the gateway call count.
- [changes.txt](changes.txt): invoices that changed against the same set in
  [iban_check](../iban_check/report.txt), the code before this fix. 2 fields fixed on every set
  (doc-67864aea62b2 issued_on, doc-b0c06da93841 country), plus spacing or case only; 0 decisions.
- [test.log](test.log): the test run's call count. Test answers are not kept here; the report gives
  counts only.

Uploaded as sub-v24: Kaggle public 0.98798, so it was dropped by the rule set before upload (keep only
if it holds 1.00000). The final submission stays sub-v23.

Scripts: [scripts/datefix](../../scripts/datefix/).
