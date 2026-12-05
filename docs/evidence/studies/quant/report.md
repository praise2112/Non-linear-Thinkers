# Quantizing LightOnOCR-3 4B: no scheme keeps the score

We ship the OCR model in bf16. Five quantization schemes were built and each was measured end to end
on the 400 train invoices. Every one changes how some pages are transcribed, and at least one invoice
then breaks in the pipeline. The best speed gain on offer was 9% (INT8 on A100).

Setup: vLLM 0.34.0, base revision b71010f, calibration on 400 train pages (one per invoice, 179 of
them after page 1) built from the base model's own transcriptions. Pipeline scores use commit deafb52.
Two bf16 runs on the same A100 already differ on 127 of 400 texts, so "texts changed" below that is noise.

| Scheme | GPU | s/page | Weights GiB | Texts changed | Printed values lost | Train 400 | Fast kernels on |
|---|---|---|---|---|---|---|---|
| bf16 (shipped) | A100 / H200 | 0.528 / 0.247 | 8.56 | 127 (bf16 vs bf16) | 0 | 0.9999 | all |
| FP8 dynamic | H200 / A100 | 0.223 / 0.521 | 5.28 | 308 (H200) | 0 | 0.9990 | Ada, Hopper only |
| INT8 W8A8 (SmoothQuant + GPTQ) | A100 | 0.481 | 5.29 | 336 | 2 | not run: 2 invoices break | Turing to Hopper |
| W8A16 GPTQ | A100 | 0.590 | 5.33 | 157 | 0 | 0.9966 (classification 0.9970) | all, no faster on A100 |
| W4A16 GPTQ | A100 | 0.557 | 3.65 | 386 | 4 (gained 3) | not run: 16 fields broken on 2 invoices | all, no faster on A100 |

How each one breaks:
- INT8 W8A8: one page repeats itself until the 5,000-token cap; doc-16d52538f5be gets the wrong subtotal.
- W8A16: keeps every printed value, but on doc-c43f94fb6da0 writes the totals block as a column of
  labels and then a column of amounts, so the total cannot be paired with its label and is lost.
  FP8 dynamic broke the same invoice.
- W4A16: one page repeats itself until the cap and that invoice comes out empty; another loses its
  IBAN and reference.

Pattern: quantization shifts the model's layout choices and makes repetition loops more likely, while
printed values mostly survive. A "values present" check alone misses this; only the full pipeline
score catches it.

Not tried: FP8 static, AWQ, quantizing the vision tower, INT8 with the linear-attention and the first
and last decoder layers kept in bf16 plus a loop guard on the OCR call. That last one is the most
promising, for at most about 10% speed.

Checkpoints (private): <hf-user>/LightOnOCR-3-4B-W8A8-INT8-invoices @ 3e45a1d,
<hf-user>/LightOnOCR-3-4B-W8A16-GPTQ-invoices @ 25b4b07, <hf-user>/LightOnOCR-3-4B-W4A16-GPTQ-invoices
@ 8e3c628, <hf-user>/LightOnOCR-3-4B-FP8-Dynamic-invoices @ 8bd3f7d.

Cost: $6.08 of HF Jobs (three a100-large jobs) and 328 Apertus calls. Scripts in explore/quant/.
