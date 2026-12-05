# Rules applied to Apertus output

Apertus v1.5 8B reads every field off the OCR text of an invoice, and reads again when one of the
checks below asks for it, or when it returns no valid JSON. PP-OCRv6, a second, plain OCR, is used only to
restore the printed spelling of a name or address Apertus has already read. Code never invents a
value: each rule drops an Apertus answer, asks Apertus again on the relevant lines, combines
Apertus answers (a due date from the issue date and the printed payment term), or replaces an
Apertus answer with what the invoice text prints. Every rule was measured on the 400 labelled
train invoices and breaks none of them.

## How we measured

For each rule, we switched that one rule off, replayed the pipeline on all 400 train invoices from
the on-disk cache of Apertus answers, and scored every field against `train.csv`. A replay never
calls Apertus. With every rule on, the replay reproduces our current train output exactly
(extraction 0.9999, classification 1.0).

- **Changed**: train invoices whose fields or decision differ between rule on and rule off.
- **Fixed**: invoices where the rule on scores higher on a field or gets the decision right.
- **Broken**: invoices where the rule on scores lower. It is 0 for every rule below.

Switching a rule off changes the input of the final decision call, which is then not in the cache.
For that call we used the verdict of the controls (not_pay when any control fails); the 8B made
exactly that decision on all 400 train invoices. A second OCR run of the same 400 PDFs, made by
the pipeline's own OCR step, also gives 0 broken for every rule; we show it where it differs from 0.

A rule with 0 changed is a guard: it covers a format or layout that the 400 train invoices do not
contain, acts only when the text proves its condition, and breaks none of them.

## 1. Checks that drop an Apertus answer or ask Apertus again

| Rule | Code | Case it covers | Train: changed / fixed / broken |
|---|---|---|---|
| Grounding: a UID whose digits the text never prints is dropped | `extraction.py:extract` | A UID the page does not print, such as the example form from the prompt | 0 / 0 / 0 (guard) |
| Grounding of re-asks: a re-ask answer is kept only if the text prints it (number, IBAN, street), or it matches a printed currency sign, postal prefix or payment term | `extraction.py:printed_number`, `reask_iban`, `reask_issuer_address`, `reask_currency`, `reask_country`, `due_from_terms` | A second answer that is not on the page | 0 / 0 / 0 (guard) |
| Number grounding: an invoice number the text does not print as a whole token is dropped, then asked again | `extraction.py:is_invoice_number` | A number cut short or with a digit changed | 0 / 0 / 0 (guard) |
| Label words: an invoice number with no digit ("Rechnung", "Faktura") is dropped, then asked again | `extraction.py:is_invoice_number` | The model copies the label word instead of the number | 3 / 3 / 0 (3 decisions fixed) |
| A label copied in front of the number is removed: "Fattura 0013/2025" becomes "0013/2025" | `extraction.py:without_label` | Label and number printed on one line | 0 / 0 / 0 (second OCR run: 1 / 1 / 0) |
| Order numbers: a number printed only after an order, customer or delivery label is dropped, then asked again | `extraction.py:labelled_only_as_order` | A delivery-note or order number read as the invoice number | 2 / 2 / 0 (2 decisions) |
| Number re-ask: after a drop above, the 8B is asked on the lines at and after an invoice label | `extraction.py:reask_number` | The first read rejected, the number still printed | 0 / 0 / 0 (second OCR run: 1 / 1 / 0, 1 decision) |
| Table-column number re-ask: when no number survives, the 8B is asked on the table cells headed as the invoice number | `extraction.py:reask_column_number` | A number printed only in a table column under a "Rechnungs-Nr." header | 0 / 0 / 0 (guard) |
| Buyer UID: Elsinore's own UID given as the issuer's is dropped | `extraction.py:to_extraction`, `is_buyer_uid` | The model takes the buyer block for the issuer | 0 / 0 / 0 (guard) |
| Buyer address: when the address read is Elsinore's (Austrasse 39, 4052 Basel), the 8B is asked again for the issuer's | `extraction.py:is_buyer_address`, `reask_issuer_address` | Same, for the address | 0 / 0 / 0 (guard) |
| UID re-ask: no well-formed UID read but a non-buyer CHE number is printed; the 8B is asked on those lines, and its answer must be one of the printed UIDs | `extraction.py:reask_uid` | The first read returns no UID although a CHE number is printed | 25 / 25 / 0 (6 decisions) |
| Currency: an answer naming a currency the text never prints is asked again on the lines with currency signs | `extraction.py:reask_currency` | A currency inferred from the issuer's country instead of the printed sign | 11 / 11 / 0 |
| Country: an answer that contradicts the postal prefix (F-74100) is asked again on the address lines | `extraction.py:reask_country` | An address abroad with a letter prefix such as F- or D- | 2 / 2 / 0 |
| Due date from terms: no due date printed but a term in days is; the 8B reads the days, code adds them to the issue date, kept only if that number of days is printed | `extraction.py:due_from_terms` | "zahlbar innert 30 Tagen" with no date | 7 / 7 / 0 |
| IBAN shape: an IBAN without country letters and check digits is dropped | `extraction.py:is_iban_shaped` | A payment reference (RF or QR) copied into the IBAN | 4 / 4 / 0 (1 decision) |
| IBAN grounding: an IBAN the text never prints is dropped, then asked again | `extraction.py:is_printed_iban` | An IBAN with a digit changed, or one built from other numbers | 0 / 0 / 0 (guard) |
| IBAN glued tail: one or two characters past the country's IBAN length are dropped, only if the rest passes the mod-97 checksum | `extraction.py:without_glued_tail` | OCR glues the next character onto the IBAN | 4 / 4 / 0 (1 decision) |
| IBAN re-ask: no IBAN read; the 8B is asked on the lines holding an IBAN-shaped string, and after a null once more with those strings listed; answer kept only if printed | `extraction.py:with_reasked_iban`, `reask_iban` | The first read returns no IBAN although one is printed | 6 / 6 / 0 (1 decision) |
| Reference shape: a payment reference that is neither 27 digits nor RF plus digits is dropped | `extraction.py:is_payment_reference` | Free text or an order reference after a "Referenz" label | 4 / 4 / 0 |
| Reference grounding: a payment reference the text never prints is dropped | `extraction.py:is_payment_reference` | A reference the model builds from the invoice number when none is printed | 0 / 0 / 0 (guard) |

## 2. Corrections from the printed text

Each correction starts from an Apertus answer and replaces it only with what the invoice prints: a
spelling or form from the OCR text, or an amount printed on the page. The one exception is the UID
form, which writes the same 9 digits in the standard CHE-ddd.ddd.ddd form.

| Rule | Code | Case it covers | Train: changed / fixed / broken |
|---|---|---|---|
| UID form: CHE-ddd.ddd.ddd when OCR dropped a dot or dash between the 9 digits | `extraction.py:canonical_uid` | "CHE-801129.095" | 2 / 2 / 0 |
| UID prefix as printed: a UID with the printed digits but a garbled prefix takes the printed form | `extraction.py:as_printed_uid` | "CH-666.415.435" for a printed "CHE-666.415.435" | Not measured exactly: switched off, it sends 54 invoices to the UID re-ask, whose answers were never asked. If that re-ask found nothing: 50 / 50 / 0 (21 decisions) |
| Legal form after the name: the name takes the legal form the text prints right after it | `extraction.py:with_legal_form` | "Pagani" for a printed "Pagani SA" | 6 / 6 / 0 |
| Legal-form look-alike: a last word one thin letter away from a printed legal form takes the printed one | `spelling.py:with_legal_form_reading` | "Sàri" read for a printed "Sàrl" | 0 / 0 / 0 (guard) |
| PP-OCRv6 spelling: a name, street or city not found verbatim in the PP-OCRv6 text takes its closest run of words there (similarity at least 0.85), never a mere look-alike glyph swap or a run that adds digits | `spelling.py:printed_spelling` | LightOnOCR corrects a printed typo ("Versoxi" to "Versoix") | 17 / 17 / 0 |
| City after the zip: the city printed most often right after the zip in the PP-OCRv6 text, when it differs from ours by a typo only | `spelling.py:city_after_zip` | A city printed with a typo in the address and correctly elsewhere | 4 / 4 / 0 |
| House-number vote: the number printed most often next to the street across both OCR texts; a tie keeps the Apertus answer | `spelling.py:voted_house_number` | One OCR misreads a digit | 2 / 2 / 0 |
| Irish postcode tail: a routing key such as "V94" takes the code printed right after it ("V94 T9PX") | `extraction.py:with_eircode_tail` | Irish Eircodes | 2 / 2 / 0 |
| Totals-read subtotal: the subtotal from the separate totals-block read, when printed and not the total copied into it | `totals.py:with_totals_subtotal` | The field read misses or misreads the net total the totals block prints | 3 / 3 / 0 (1 decision) |
| Net-labelled subtotal: the totals-read subtotal may equal the total when its line prints a net label | `totals.py:is_labelled_net` | A 0 % VAT invoice whose net total is also the gross total | 0 / 0 / 0 (guard) |
| Net total closing the sum: when no printed VAT amount bridges subtotal and total, the one amount on a net-labelled line that does replaces the subtotal | `totals.py:with_net_total_subtotal` | A VAT base read as the net total on a multi-rate invoice | 0 / 0 / 0 (guard) |
| Summed VAT bases: when the subtotal is one of several VAT bases and every net-total row prints their sum, the subtotal becomes that sum | `totals.py:with_summed_bases_subtotal` | A VAT base read as the net total when the VAT amounts are not printed as one sum | 0 / 0 / 0 (guard) |
| Unprinted total: a total the text never prints, or one repeating the subtotal without a total label, is dropped | `totals.py:without_unprinted_total` | A total not printed on the page, or the subtotal repeated as the total | 10 / 10 / 0 (10 decisions) |

## 3. The not_pay rules

The rules in `checks.py:check` and `checks.py:check_sums`, run on our current train extractions.
Train holds 232 not_pay and 168 pay invoices. At least one rule fires on all 232 not_pay invoices
and none fires on any of the 168 pay invoices. "Alone" counts the not_pay invoices where it is the
only rule firing.

| Rule | Fires on not_pay | Fires on pay | Alone |
|---|---|---|---|
| `missing_field`: no UID (29), number (8), total (14) or IBAN (20) | 71 | 0 | 71 |
| `uid_unknown`: the UID is not in `vendors` | 87 | 0 | 50 |
| `already_paid`: vendor and number are in `paid_invoices` | 31 | 0 | 31 |
| `blacklisted`: UID (13), IBAN (11) or name (13) on the blacklist | 37 | 0 | 0 |
| `iban_mismatch`: the IBAN differs from the vendor record | 10 | 0 | 8 |
| `iban_checksum`: the IBAN fails mod-97 | 10 | 0 | 8 |
| `qr_mismatch`: the payment QR code differs from the IBAN, amount, currency or reference read, and both OCR texts print the value read (407 of 600 invoices decode; none differs) | 0 | 0 | 0 |
| `iban_unconfirmed`: the texts print two or more distinct IBANs that pass mod-97, and the IBAN read is neither the vendor's on file nor one in a QR code. No train invoice prints two valid IBANs, so it has no train evidence; it stops a line in the invoice that tells the 8B to report another IBAN, which the 8B follows (12 of 15 train pay invoices with no QR code and no vendor IBAN came out pay to the injected IBAN without it) | 0 | 0 | 0 |
| `sums_wrong`: subtotal plus VAT is not the total (25), a VAT line is not rate times base (6), or the VAT bases do not add up to the subtotal (6) | 25 | 0 | 25 |
| `reference_checksum`: the QR reference fails its mod-10 check digit or the RF reference fails mod-97 | 0 | 0 | 0 |
| `due_before_issue`: the due date is before the issue date | 0 | 0 | 0 |

The sums check works on a separate 8B read of the totals block (subtotal, VAT lines, total). Its
safeguards, each switched off in turn on the same 400 invoices:

| Safeguard | Code | Switched off |
|---|---|---|
| A failed sum is confirmed by an 8B re-read, shown its first answer, before it counts | `totals.py:reread_totals` | 1 pay invoice turns not_pay (an 8B misread) |
| The re-read keeps the subtotal and total we report, so it cannot repair a printed error | `totals.py:with_reported_amounts` | 1 not_pay invoice turns pay |
| A base missing from the VAT lines but printed on a 0 % line counts | `checks.py:printed_at_zero_rate` | 0 changed (guard) |
| A VAT rate read as over 30 % is divided by 10 ("8,1 %" read as 81) | `totals.py:extract_totals` | 0 changed (guard) |

**Rounding tolerance.** Two amounts count as equal when they differ by at most 0.06
(`checks.py:ROUNDING`). On train, every sum on an invoice the sums check passes is off by at most
0.01, which is rounding to the cent (168 pay and 207 not_pay invoices). The smallest real error
among the 25 invoices it flags is 0.36, then 6.38. A tolerance of 0.06 sits between the two with
room on both sides.
