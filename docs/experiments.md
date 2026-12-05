# Experiments

## Start here

- **Final run:** sub-v23, [row 53](evidence/runs/53-sub-v23/): train 400 0.9999 (extraction 0.9999,
  classification 1.0), Kaggle public 1.00000.
- **Expected score on unseen invoices:** 0.9761, the blind run on 201 train invoices nobody had
  looked at ([row 17](evidence/runs/17-fresh201-blind/)). Where it lost points, by document kind,
  language, currency, pages and vendor: [breakdowns](evidence/studies/breakdowns/README.md).
- **What each pipeline part is worth:** [one table](evidence/studies/breakdowns/README.md#what-each-part-is-worth).
- **Any number in the report or the deck:** [find a claim](evidence/README.md#find-a-claim).
- **How we measured:** [splits and protocol](#how-we-measured).

Every version of the pipeline and every experiment we measured, oldest first, with its scores.
The method behind the numbers is in [How we measured](#how-we-measured); the rules the pipeline
applies, each with its train evidence, are in [rules.md](rules.md). Each row links to its evidence
folder: the predictions, the recomputed scores, the code version and how it was run
([how to read it](evidence/README.md)).

How to read the table:
- **Score** is the Kaggle metric: extraction score x balanced accuracy of `pay`/`not_pay`. When the
  decision score is below 1.0 it follows in brackets as `C`, for example `0.9866 (C 0.9940)`.
- Every number without a mark was recomputed on 5 Dec from the run's saved predictions with
  `make score PREDICTIONS=<csv> ONLY_SUBMITTED=true`; [rescore.py](evidence/scripts/rescore.py) does the
  same for every evidence folder and writes its `score.txt`. A number marked `(t)` comes from our
  working notes and has no saved CSV. `n/a` means not measured.
- **Splits**: `s40` sample 40, `b80` bench 80, `h119` held-out 119, `f201` fresh 201, `t400` all
  400 train invoices, `pub` the Kaggle public half of test. The "Other" column holds sets outside
  the four main ones (s40, the 42 digital PDFs, 100-invoice subsets, a live run of 20).
- **Time** is CET on 4 Dec unless marked "5 Dec".
- **Evidence**: "run" links the row's folder with its train predictions and `score.txt`; "notes
  only" means no predictions were saved; "test check" means only test predictions exist, so the
  folder gives counts and hashes instead of the file; "report" means a written study. `tag` is the
  git tag of an uploaded submission and its commit; a hash in "Kept?" is the commit that brought
  the change in.
- Versions v1 to v16 were never committed; git history starts at `sub-v17`. v5, v6 and v8 left
  only test predictions, so they have no row.

## Timeline

| # | Id | Time | What changed | Splits | b80 | h119 | f201 | t400 | Other | Kaggle pub | Kept? | Evidence |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | tess_8b_sample v1-v3 | 14:50-14:52 | Tesseract 5.5 OCR, Apertus 8B fields read, three prompt versions, no decision | s40 | n/a | n/a | n/a | n/a | extraction only: 0.8363, 0.8335, 0.8431 | n/a | prompt v3 kept | [run](evidence/runs/01-tess-8b-sample/) |
| 2 | tess_full_sample | 14:54 | First full pipeline: Tesseract, 8B fields read, code checks, decision | s40 | n/a | n/a | n/a | n/a | s40 0.5480 (C 0.6500) | n/a | baseline | [run](evidence/runs/02-tess-full-sample/) |
| 3 | tess_full_sample_v2 | 14:55 | 8B reads the totals block alone (VAT rate, base, amount), 70B confirms | s40 | n/a | n/a | n/a | n/a | s40 0.6112 (C 0.7250) | n/a | totals read kept, Tesseract dropped | [run](evidence/runs/03-tess-full-sample-v2/) |
| 4 | lighton08_sample | 15:00 | LightOnOCR-3 0.8B replaces Tesseract | s40 | n/a | n/a | n/a | n/a | s40 0.8659 (C 0.9000) | n/a | OCR family kept | [run](evidence/runs/04-lighton08-sample/) |
| 5 | lighton08_sample_v2 | 15:26 | Prompt v2 | s40 | n/a | n/a | n/a | n/a | s40 0.9168 (C 0.9500) | n/a | kept | [run](evidence/runs/05-lighton08-sample-v2/) |
| 6 | lighton08_sample_v3 | 15:49 | Prompt v3 | s40 | n/a | n/a | n/a | n/a | s40 0.9231 (C 0.9500) | n/a | kept | [run](evidence/runs/06-lighton08-sample-v3/) |
| 7 | LightOn 4B | about 16:00 | LightOnOCR-3 4B instead of 0.8B, prompt v3 | s40, b80, h119 | 0.945 (t) | 0.951 (t) | n/a | n/a | s40 0.982 (t) | n/a | kept (OCR to this day) | [notes only](evidence/runs/07-lighton-4b/) |
| 8 | checks-1 | about 16:00 | Code checks: UID re-ask, invoice-number check | b80, h119 | 0.989 (t) | 0.974 (t) | n/a | n/a | n/a | n/a | kept | [notes only](evidence/runs/08-checks-1/) |
| 9 | v4 | 16:25 | Grounding: an amount the text never prints is dropped | b80, h119 | 0.9908 | 0.9815 | n/a | n/a | n/a | not uploaded | kept | [run](evidence/runs/09-v4/) |
| 10 | bake-off: MinerU 2.5 Pro | 16:09 | Same pipeline, OCR swapped (earlier prompt) | b80 | 0.9435 (C 0.9625) | n/a | n/a | n/a | n/a | n/a | dropped | [run](evidence/runs/10-bakeoff-mineru/) |
| 11 | bake-off: PaddleOCR classic | 16:10 | Same, OCR swapped (earlier prompt) | b80 | 0.8888 (C 0.9250) | n/a | n/a | n/a | n/a | n/a | dropped | [run](evidence/runs/11-bakeoff-paddleocr/) |
| 12 | bake-off: surya | 16:10 | Same, OCR swapped (earlier prompt); revenue-gated weights | b80 | 0.9695 (C 0.9875) | n/a | n/a | n/a | n/a | n/a | dropped | [run](evidence/runs/12-bakeoff-surya/) |
| 13 | bake-off: marker | 16:31 | Same, OCR swapped; revenue-gated weights | b80 | 0.9780 (C 0.9875) | n/a | n/a | n/a | n/a | n/a | dropped | [run](evidence/runs/13-bakeoff-marker/) |
| 14 | bake-off: Nemotron Parse | 16:31 | Same, OCR swapped; finds values, loses 5 decisions | b80 | 0.9248 (C 0.9375) | n/a | n/a | n/a | n/a | n/a | dropped | [run](evidence/runs/14-bakeoff-nemotron-parse/) |
| 15 | v7 | 16:32 | Currency re-ask, reference shape check (27 digits or RF), subtotal from the totals read, invoice label stripped from the number | b80, h119 | 0.993 (t) | 0.989 (t) | n/a | n/a | n/a | not uploaded | kept | [notes only](evidence/runs/15-v7/) |
| 16 | v9 | 16:39 | v7 plus country and due-date re-asks | b80, h119 | 0.9961 | 0.9935 | n/a | n/a | n/a | not uploaded | kept | [run](evidence/runs/16-v9/) |
| 17 | fresh201 blind | 16:52 | v9 run on the 201 train invoices nobody had looked at; score written down before reading any error | f201 | n/a | n/a | 0.9761 (C 0.9855) | n/a | n/a | n/a | blind estimate | [run](evidence/runs/17-fresh201-blind/) |
| 18 | v10 | 16:55 | 70B VAT re-read keeps the printed subtotal and total (it was repairing printed errors) | all 4 | 0.9822 (C 0.9875) | 0.9938 | 0.9849 (C 0.9938) | 0.9866 (C 0.9940) | n/a | not uploaded | kept | [run](evidence/runs/18-v10/) |
| 19 | v11 | 16:56 | total == subtotal kept only when a total label sits on the amount's line (first version broke 2 true totals, narrowed) | all 4 | 0.9961 | 0.9938 | 0.9855 (C 0.9938) | 0.9902 (C 0.9970) | n/a | not uploaded | kept | [run](evidence/runs/19-v11/) |
| 20 | v12 | 16:57 | 70B IBAN re-ask; OCR-glued tail trimmed only if mod-97 then passes | all 4 | 0.9961 | 0.9938 | 0.9945 | 0.9946 | n/a | not uploaded | kept | [run](evidence/runs/20-v12/) |
| 21 | v13 | 17:21 | PP-OCRv6 second OCR restores the printed spelling of issuer name, street, city (23 fixed, 0 broken) | all 4 | 0.9981 | 0.9989 | 0.9998 | 0.9992 | n/a | not uploaded | kept | [run](evidence/runs/21-v13/) |
| 22 | lighton08_bench | 17:46 | LightOn 0.8B on bench 80 with current code | b80 | 0.9764 (C 0.9875) | n/a | n/a | n/a | n/a | n/a | dropped | [run](evidence/runs/22-lighton08-bench/) |
| 23 | v14 | 17:57 | Code review: 13 fixes (error invoice gets not_pay, atomic cache, failures cached, foreign VAT not a UID, prompt injection guard) | all 4 | 0.9981 | 0.9989 | 0.9998 | 0.9992 | n/a | not uploaded | kept | [run](evidence/runs/23-v14/) |
| 24 | v14_offline | 17:57 | Rerun of test with a dead gateway, cache only | test | n/a | n/a | n/a | n/a | test CSV byte-identical, 0 calls | n/a | proof of replay | [test check](evidence/runs/24-v14-offline/) |
| 25 | ablate_B | 18:03 | No 70B anywhere | all 4 | 0.9981 | 0.9989 | 0.9846 (C 0.9877) | 0.9918 (C 0.9940) | n/a | n/a | dropped then; 70B jobs later moved to the 8B (row 46) | [run](evidence/runs/25-ablate-b/) |
| 26 | ablate_C | 18:00 | Code decides, no decision call | all 4 | 0.9981 | 0.9989 | 0.9998 | 0.9992 | n/a | n/a | not adopted: Apertus must decide | [run](evidence/runs/26-ablate-c/) |
| 27 | ablate_D | 18:00 | No 70B VAT re-read | all 4 | 0.9981 | 0.9883 (C 0.9894) | 0.9936 (C 0.9938) | 0.9932 (C 0.9940) | n/a | n/a | dropped | [run](evidence/runs/27-ablate-d/) |
| 28 | ablate_E | 18:00 | No targeted re-asks | all 4 | 0.9628 (C 0.9750) | 0.9775 (C 0.9894) | 0.9639 (C 0.9753) | 0.9675 (C 0.9792) | n/a | n/a | dropped | [run](evidence/runs/28-ablate-e/) |
| 29 | ablate_F | 18:00 | No totals read | all 4 | 0.9352 (C 0.9375) | 0.9573 (C 0.9583) | 0.9362 (C 0.9375) | 0.9425 (C 0.9440) | n/a | n/a | dropped | [run](evidence/runs/29-ablate-f/) |
| 30 | ablate_G | 18:09 | 8B decides, 70B only on demand (70B calls 1.09 to 0.09 per invoice) | all 4 | 0.9981 | 0.9989 | 0.9998 | 0.9992 | n/a | n/a | adopted in row 40 | [run](evidence/runs/30-ablate-g/) |
| 31 | v15_guard | 18:24 | Re-ask when the 8B gives Elsinore's own address as the issuer's | all 4 | 0.9981 | 0.9989 | 0.9998 | 0.9992 | n/a | not uploaded | kept | [run](evidence/runs/31-v15-guard/) |
| 32 | v16_audit | 18:42 | Audit fixes: UID whose digits are never printed dropped, more invoice and total labels, amounts like `845,-`, dates after a place name | all 4 | 0.9981 | 0.9989 | 0.9998 | 0.9992 | n/a | not uploaded | kept | [run](evidence/runs/32-v16-audit/) |
| 33 | repo_path_train | 18:46 | v14 code on a fresh OCR run through the repo path (`make ocr-hf`); 134 of 400 texts differ | t400 | n/a | n/a | n/a | 0.9957 (C 0.9970) | n/a | n/a | exposed "Faktura" as the number | [run](evidence/runs/33-repo-path-train/) |
| 34 | sub-v17 (v17_number) | 18:48, uploaded 19:06 | Number re-ask when code rejects the 8B's number; null first answers never re-asked | all 4 | 0.9981 | 0.9989 | 0.9998 | 0.9992; repo-path texts 0.9990 | n/a | 0.97540 | kept | [run](evidence/runs/34-sub-v17/), tag `sub-v17` (00c1749) |
| 35 | 0% prompt fix | about 19:10 | Prompt sentence "a 0% line is a VAT line" | n/a | n/a | n/a | n/a | n/a | n/a | n/a | dropped: lost a real printed error (doc-a8614e0f3ec6) | [notes only](evidence/runs/35-zero-vat-prompt-fix/) |
| 36 | sub-v18 (v18_zero) | 19:14, scored 19:19 | Sums check accepts a VAT base printed on a 0% line; 2 test decisions to pay | all 4 | 0.9981 | 0.9989 | 0.9998 | 0.9992 | n/a | 0.99707 | kept | [run](evidence/runs/36-sub-v18/), tag `sub-v18` (13ce617) |
| 37 | sub-v19-nopaddle (v18_nopaddle) | 19:32, scored 19:44 | v18 without the PP-OCRv6 second OCR | all 4 | 0.9961 | 0.9938 | 0.9945 | 0.9946 | n/a | 0.99592 | dropped | [run](evidence/runs/37-sub-v19-nopaddle/), tag `sub-v19-nopaddle` (0d17809) |
| 38 | OCR challenger | 19:33-20:02 | Smaller text sources with the same pipeline: 0.8B everywhere; PDF text layer; PP-OCRv6 alone (plain / rows); cascade (0.8B unless flagged, then 4B, simulated); router (photos to 4B, rest to 0.8B) | b80, t400, 42 digital | 0.8B 0.9828 (C 0.9875); PP-OCRv6 0.9375 (C 0.9625) / 0.9164 (C 0.9375); cascade 0.9981; router 0.9981; 4B 0.9981 | n/a | n/a | router 0.9891 (C 0.9911); 4B 0.9992 | 42 digital: text layer 0.9733 (C 0.9773), 4B 0.9993 | n/a | all dropped, one 4B kept | [run](evidence/runs/38-ocr-challenger/) |
| 39 | fastjob_test | 19:47 | Paddle installs while LightOn runs in the HF job: OCR job 16.5 to 11.6 min | test | n/a | n/a | n/a | n/a | 200 test decisions equal sub-v18, 1 field drifted | n/a | kept (0bf2567) | [test check](evidence/runs/39-fastjob-test/) |
| 40 | v20_simple | 20:05 | Variant G in code: 8B decides, 70B only re-reads | all 4 | 0.9981 | 0.9989 | 0.9998 | 0.9992 | test CSV = sub-v18 | not uploaded alone | kept, shipped in sub-v21 (8b581ad) | [run](evidence/runs/40-v20-simple/) |
| 41 | sub-v21 (v21_fixes) | 20:19, scored 20:42 | City and house number as printed next to the zip, UID in `CHE-ddd.ddd.ddd` form, full Irish postcode (10 train fields fixed, 0 broken; 7 test fields) | all 4 | 1.0000 | 0.9995 | 1.0000 | 0.9999 | n/a | 0.99769 | kept | [run](evidence/runs/41-sub-v21/), tag `sub-v21` (a1c1f13) |
| 42 | fastocr: A100 FP8 | 21:05 | OCR weights in FP8 on A100 | t400 | n/a | n/a | n/a | 0.9916 (C 0.9927) | n/a | n/a | dropped | [run](evidence/runs/42-fastocr-a100-fp8/) |
| 43 | fastocr: lower resolution | 20:41 (job start) | Longest page edge 1536 or 1280 px instead of 2048 (24-33% faster) | presence only | n/a | n/a | n/a | n/a | printed values lost: 6 (1536), 12 (1280) of the 3769 the base run finds | n/a | dropped | [report](evidence/runs/43-fastocr-lower-resolution/) |
| 44 | fastocr: conc64_tuned_retry | 21:29 | 64 invoices in flight, 3 serving flags, one retry per page (0.615 to 0.528 s/page) | t400 | n/a | n/a | n/a | 0.9999 | n/a | n/a | kept (b2b0bd0) | [run](evidence/runs/44-fastocr-conc64/) |
| 45 | v22_gap | 21:04 | 4 general fixes from two unlabelled gap hunts on test: net total as subtotal, net-labelled subtotal equal to total, number from a table column, one-letter legal-form misread | all 4 | 1.0000 | 0.9995 | 1.0000 | 0.9999 | n/a | not uploaded | superseded by row 46 | [run](evidence/runs/45-v22-gap/) |
| 46 | sub-v22 (v22b_zero_row, v22_final) | 21:09, scored 21:43 | Plus a 0% VAT base split across a table row's lines; 1 test decision to pay | all 4 | 1.0000 | 0.9995 | 1.0000 | 0.9999 | n/a | 1.00000 | kept (final selection) | [run](evidence/runs/46-sub-v22/), tag `sub-v22` (22240f8) |
| 47 | 8bonly_r1 | 22:02 | Every 70B job moved to the 8B, first try | all 4 | 1.0000 | 0.9995 | 0.9910 (C 0.9938) | 0.9955 (C 0.9970) | n/a | n/a | fixed in r2 (5 IBANs and 1 decision broken) | [run](evidence/runs/47-8bonly-r1/) |
| 48 | 8bonly_r2, r3 | 22:03-22:06 | IBAN re-ask lists the IBAN-shaped strings; JSON repair note instead of a 70B fallback | all 4 | 1.0000 | 0.9995 | 1.0000 | 0.9999 | test CSV = sub-v22 | n/a | kept (d1433b9) | [run](evidence/runs/48-8bonly-r2-r3/) |
| 49 | H200 FP8, 100 invoices | 22:03, 22:12 | FP8 OCR on H200; the 8B invented a reference (`RF20240001`), fixed by dropping a reference the text never prints (d09eb03) | 100-invoice subset | n/a | n/a | n/a | n/a | sub100: 0.9985 before the fix, 0.9996 after; bf16 texts 0.9996 | n/a | reference fix kept | [run](evidence/runs/49-h200-fp8-sub100/) |
| 50 | lean_read | 22:10 | Fields and totals in one merged 8B read | all 4 | 1.0000 | 0.9986 | 1.0000 | 0.9996 | n/a | n/a | dropped (2 fields broken, 1 fixed; an issue date read a month off) | [run](evidence/runs/50-lean-read/) |
| 51 | h200_bf16_d09 | 22:13 | OCR job on an H200 in bf16 | all 4 | 1.0000 | 0.9995 | 1.0000 | 0.9999 | n/a | n/a | kept (c62fcef) | [run](evidence/runs/51-h200-bf16/) |
| 52 | h200_ofp8_d09 | 22:15 | FP8 OCR on H200, all 400, with the reference fix | all 4 | 0.9995 | 0.9990 | 0.9989 | 0.9990 | n/a | n/a | dropped | [run](evidence/runs/52-h200-fp8/) |
| 53 | sub-v23 (v23_qr) | 22:33, scored 22:37 | 8B only, no 70B at runtime; reference, IBAN and number grounding; new not_pay checks (reference checksum, due before issue, summed VAT bases, QR contradicts print) that change no train or test answer; PDF text layer replaces PP-OCRv6 on digital pages | all 4 | 1.0000 | 0.9995 | 1.0000 | 0.9999 | test CSV = sub-v22 | 1.00000 | kept (final selection candidate) | [run](evidence/runs/53-sub-v23/), tag `sub-v23` (ff4dec6) |
| 54 | deploy: concurrent reads | 22:50 | Fields read and totals read run at the same time; re-check reuses the first totals answer | t400 by cached replay | 1.0000 | 0.9995 | 1.0000 | 0.9999 | test byte-identical to sub-v23 | no new upload | kept (e25d415) | [run](evidence/runs/54-deploy-concurrent-reads/) |
| 55 | quant: A100 bf16 baseline | 23:16 | Fresh bf16 OCR run for the quantization study | all 4 | 1.0000 | 0.9995 | 1.0000 | 0.9999 | n/a | n/a | reference | [run](evidence/runs/55-quant-a100-bf16/) |
| 56 | quant: W8A16 | 23:18 | 8-bit weights (GPTQ) | all 4 | 1.0000 | 0.9995 | 0.9933 (C 0.9938) | 0.9966 (C 0.9970) | n/a | n/a | dropped | [run](evidence/runs/56-quant-w8a16/) |
| 57 | quant: INT8 W8A8 | 23:30 | 8-bit weights and activations (9% faster) | 100 subset, 2 risk invoices | n/a | n/a | n/a | not run | sub100 1.0000; risk 2: 0.9808 (bf16 1.0000) | n/a | dropped: one page loops, a subtotal breaks | [run](evidence/runs/57-quant-int8/) |
| 58 | quant: W4A16 | 23:49 | 4-bit weights | 4 risk invoices | n/a | n/a | n/a | not run | risk 4: 0.7115 (bf16 1.0000) | n/a | dropped: 16 fields broken on 2 invoices | [run](evidence/runs/58-quant-w4a16/) |
| 59 | compare_pipelines live 20 | 23:10-23:35 | Same 20 train invoices, live gateway, empty cache: sub-v22, a teammate's 70B Thinking pipeline (`qr_architecture`), deploy (= sub-v23) | live 20 | n/a | n/a | n/a | n/a | sub-v22 1.0000; teammate 0.9942; deploy 1.0000 | teammate 0.99984 | ours kept | [run](evidence/runs/59-compare-pipelines-live20/) |
| 60 | spec: suffix decoding | 5 Dec 00:16 | Suffix speculative decoding on the OCR server: one invoice 9.8 to 5.5 s median on A100 | all 4 | 1.0000 | 0.9995 | 1.0000 | 0.9999 | n/a | no new upload | kept (a9e56dd) | [run](evidence/runs/60-spec-suffix-decoding/) |
| 61 | sub-v24 (date-country) | 5 Dec 09:30 | Issue-date and country prompt fix on top of the `iban_unconfirmed` check (c688de6) | t400 on 5 OCR text sets | n/a | n/a | n/a | 1.0000 | t400 1.0000 on all 5 OCR text sets | 0.98798 | dropped: the rule set before upload kept it only if it held 1.00000 | [report](evidence/studies/datefix/README.md) |

Each uploaded file was checked byte for byte against the test predictions of its run. The
`sub-v22` and `sub-v23` uploads are the same file. The six uploads before sub-v24 are in the folders of rows 34,
36, 37, 41, 46 and 53 as `test_submission.csv`, each README with both hashes.

## How we measured

**Splits.** The 400 train invoices were split before tuning, so we always knew which numbers
were honest:
- **Sample 40** (s40): picked for the OCR bake-off, 16 photos, 16 scans, 8 digital, including
  the 7 invoices Tesseract misread and 11 with several VAT rates. Cheap first checks.
- **Bench 80** (b80): sample 40 plus 40 more photos. Used for tuning prompts and checks, so its
  score is optimistic.
- **Held-out 119** (h119): never used for prompt work. The honest number until 16:50.
- **Fresh 201** (f201): OCR'd and scored blind at 16:52, before anyone read an error. That gave
  0.9761, our estimate for unseen data. The first Kaggle score, 0.97540, landed next to it.
- Once we fixed what fresh 201 showed, no train invoice was blind any more. From then on the
  Kaggle public half was the only unseen check, and the private half decides the ranking.

**Every change is rescored on all 400 and diffed per invoice.**
[score400.sh](evidence/scripts/score400.sh) runs the pipeline on all three train sets and on test,
then scores each set. [compare_runs.py](evidence/scripts/compare_runs.py) lists every decision and
field that changed between two runs, marked fixed, broken or still wrong against the train answers. A
change is kept only if train does not drop and nothing breaks. The number of changed test answers
is reported as a count, never used to pick a version. Examples where this rule stopped a change:
the total-label check (row 19) first nulled 2 true totals and was narrowed; the 0% VAT prompt fix
(row 35) lost a real printed error and was replaced by a code fix; the first 8B-only run (row 47)
broke 5 IBANs and 1 decision and was fixed before adoption. OCR changes are judged on the full
pipeline, not only on "is the printed value in the text": the quantized models kept almost every
value but still broke invoices through layout changes.

**Cached replay costs 0 calls.** Every Apertus call runs at temperature 0 and is cached on disk
under a sha256 of the request and schema, failed answers included. A rescore of all 400 only
calls the gateway for requests that changed. A rerun of test with a dead gateway gave a
byte-identical CSV with 0 calls (row 24), and the 400-invoice replay of sub-v22 and sub-v23 also
made 0 calls (row 54). GPU OCR is not repeatable between runs (127 to 134 of 400 texts differ,
mostly in layout markup), so the OCR texts are kept with each run, and every OCR experiment is
compared with a fresh bf16 run as the noise floor.

**Kaggle uploads.** Seven uploads in total, each from a committed version (`sub-v17` ... `sub-v24`) and
each a real method change. The rules (6(c)(iii)) ban using submissions to find single answers, so
we never uploaded a file to test single answers: each upload carried a method measured on train first.
sub-v24 changed 3 test answers as a side effect of a general prompt fix, and we set the rule to keep
it only at 1.00000 before uploading; it scored 0.98798 and was dropped. When two candidate files for
sub-v22 differed in one test decision, we uploaded only one and kept it whatever the score.
sub-v23 gives the same answers as sub-v22; it was uploaded to put the single-model commit behind a
public score.

**Beyond the two board scores.** At sub-v23 on train 400 only two fields are below 1.0
(`issued_on` 0.9975, `issuer.address` 0.9995; [field report](evidence/runs/53-sub-v23/field_report.txt)),
and every one of the 232 `not_pay` invoices is caught, across all 10 reasons
([recall by reason](evidence/studies/compare_pipelines/report.md#not_pay-recall-by-reason)).

**Studies.** The robustness, rerun, quantization, speed and pipeline-comparison numbers in the
report come from the studies in [evidence/studies](evidence/README.md#studies).

## Decisions that moved the score most

1. **LightOnOCR-3 instead of Tesseract.** Sample 40 went from 0.6112 (Tesseract) to 0.8659 (0.8B),
   then 0.982 (4B, notes only). On bench 80 the 4B beat every other open OCR we ran end to end
   (rows 10-14: next best marker 0.9780, surya 0.9695).
2. **A separate totals read.** Without it the sums rule cannot fire: train 400 falls from 0.9992
   to 0.9425 (row 29). Its first use took Tesseract's decision score from 0.650 to 0.725 (row 3).
3. **Code checks on every field.** UID re-ask, number check and grounding took bench 80 from
   0.945 to 0.991 and held-out 119 from 0.951 to 0.982 (notes; the saved v4 CSVs recompute to
   0.9908 and 0.9815) (rows 7-9).
4. **Targeted re-asks.** Switching them off drops train 400 from 0.9992 to 0.9675 (row 28).
5. **Fixes from the blind set.** Three general bugs found on fresh 201 took it from 0.9761 to
   0.9945, and train 400 to 0.9946 with every decision right (rows 17-20).
6. **PP-OCRv6 as a second OCR for printed spelling.** Train 400 from 0.9946 to 0.9992 (row 21).
   Without it the public score is 0.99592 instead of 0.99707 (rows 36-37).
7. **Accept a VAT base printed on a 0% line.** Train unchanged at 0.9992, public from 0.97540 to
   0.99707 (rows 34, 36).
8. **Read addresses and table values as printed.** Train 400 from 0.9992 to 0.9999, public from
   0.99707 to 0.99769 (sub-v21), then 1.00000 (sub-v22) (rows 41, 46).
