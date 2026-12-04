# Optional invoice Memory Layer

## Integration point

Memory is an opt-in layer in src/invoice_pipeline/__main__.py. The existing OCR, extraction steps,
totals checks, deterministic Records rules, decision model, and submission CSV remain in place.
When Memory is disabled, decide receives the original system and user prompts byte-for-byte as
before. When enabled, the same final decision call receives an additional advisory context section.
No extra model is used and no extraction field is filled or replaced from history.

Run the existing prediction flow without Memory:

    make predict

Enable Memory:

    make predict MEMORY=true

At the CLI level, the corresponding switch is --memory. Memory reads the same records path passed
to --records (default data/elsinore.sqlite).

## Data inspected

The database was inspected through a read-only SQLite URI. Its tables and observed row counts:

| Table | Rows | Available fields |
| --- | ---: | --- |
| vendors | 140 | vendor_key, uid, name, iban, street, house_number, zip, city, country |
| paid_invoices | 632 | vendor_key, invoice_number, issued_on, total, currency, paid_on |
| blacklist | 20 | name, uid, iban, reason |

paid_invoices.vendor_key references vendors.vendor_key. The database has no alias table, payment
method field, or payment-reference field. Accordingly, this layer does not invent aliases or infer
payment methods/references. Name spelling similarity is a supporting string-similarity score, not
a probability or confirmed alias.

## Context contents

- Vendor evidence: an exact normalized UID ranks first and is the only identity confirmation.
  Name similarity and exact IBAN matches are supporting evidence. Candidate attributes explicitly
  indicate match, difference, invoice value missing, or database value missing.
- Historical invoice patterns: counts and amount ranges by currency for the matched exact-UID
  vendor, plus at most five recent paid invoice numbers/dates/totals/currencies/paid dates.
- Terminology: original OCR line, suggested concept, dictionary term, and a non-probabilistic
  similarity score. OCR text is not rewritten.
- Regional hints: country is supplied only from an exact-UID vendor record; language is never used
  to infer country. Explicit invoice currency tokens remain separate.
- Discrepancies: changes to IBAN, currency absent from history, out-of-range totals, and a repeated
  invoice number may be noted for review. They are not added as failed controls.
- Blacklist evidence: looked up separately and includes matching attribute, recorded database
  reason, and a human-review warning. The Memory context is not a fraud conclusion.

The decision prompt explicitly states that Memory is advisory and must not change printed values.
Existing deterministic control hits still govern the current decision policy. Historical-only
discrepancies do not independently produce not_pay.

## Read-only and failure behavior

Memory uses a URI with mode=ro, enables PRAGMA query_only, binds all invoice-derived values as SQL
parameters, streams vendor-name candidates rather than materializing the vendor table, and caches
repeated candidate lookups in a bounded in-process cache. The existing Records reader also opens
the same database read-only; its existing rules are otherwise unchanged.

If Memory initialization or a per-invoice lookup fails, the invoice proceeds without Memory and
the original decision prompt is used. The existing required Records rules still need a readable
database, as they did before this change.

Full IBAN values are not included in Memory context. Invoice numbers and history values are used
only in the local decision request and local reasons artifact; keep those files private. The layer
does not log invoice text, account values, or blacklist identifiers.

## Evaluation status and limitations

No external API calls or leaderboard submissions were made. A controlled baseline-versus-Memory
model evaluation was not run because this task prohibits external calls. Therefore there is no
measured score, field-accuracy change, decision change, or latency comparison, and no improvement
claim is made. Tests exercise provider behavior and decision-prompt wiring using synthetic SQLite
fixtures and mocked clients.

This database contains only paid-invoice history, so it cannot explain why an invoice was paid or
describe unpaid invoice patterns. Sparse vendor attributes remain unknown, not contradictions.
The dataset contains no payment-method or payment-reference history and no explicit vendor alias
records.
