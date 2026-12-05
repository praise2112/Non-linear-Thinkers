# Apertus calls per invoice

Backs "3.3 Apertus calls per invoice" in the report and the deck.

[test_calls.txt](test_calls.txt) is a replay of the 200 test invoices from the Apertus answer
cache with the deploy code (`a9e56dd`), one invoice at a time, made with
[scripts/calls/count_calls.py](../../scripts/calls/count_calls.py). A cache miss would stop the
run, so it made 0 gateway calls. Its output CSV is byte-identical to the sub-v23 upload, so the
counts are those of the submitted run. Only counts are kept; no test answer is stored here.

- 661 calls on 200 invoices: 200 fields reads, 200 totals reads, 200 decisions, 45 re-asks on 37
  invoices, 15 totals re-checks, and 1 JSON repair retry (the same question asked again because
  the first answer held no JSON). Without the retry that is the 660 calls, 3.3 per invoice, of the report.
- 150 invoices need exactly 3 calls (149 plus the one whose extra call is the retry). The most
  any invoice needs is 6.
- Characters per invoice: about 16,050 sent and 818 received.

On train 400 the same pipeline makes 3.22 calls per invoice, and on 20 live train invoices the
gateway counted about 5,700 tokens in and 415 out per invoice
([compare_pipelines](../compare_pipelines/report.md)).
