# Models

Every model we used, at runtime or only while developing. Revisions are Hugging Face commit
shas.

## Runtime

These run when `make predict` builds a submission.

| Model | Revision | Role | Licence |
| --- | --- | --- | --- |
| Apertus v1.5 8B, [`swiss-ai/Apertus-v1.5-8B`](https://huggingface.co/swiss-ai/Apertus-v1.5-8B), served as `apertus-v1-5-8b` (`LLM_NAME`) | `1519de0ae7f3d114879291810a58259966f64c99` on the Hub; the gateway does not report the revision it serves | Reads the invoice fields as printed strings, reads the totals block, re-asks on the relevant lines for an invoice number, a missing UID or IBAN, a currency, a country, a due date, or an issuer address that is the buyer's; checks its totals read again when the sums fail; decides `pay` or `not_pay` with a reason | Apache-2.0 |
| LightOnOCR-3 4B, [`lightonai/LightOnOCR-3-4B`](https://huggingface.co/lightonai/LightOnOCR-3-4B) | `b71010f095dc3735de7ee6b9969bff8f8f50b39a`, pinned in `src/invoice_pipeline/ocr.py` | Turns each PDF page into text, served by vLLM 0.34.0 | Apache-2.0 |
| PP-OCRv6 medium, detection and recognition (`PP-OCRv6_medium_det`, `PP-OCRv6_medium_rec`), through PaddleOCR | paddleocr 3.7.0 and paddlepaddle 3.2.2, pinned in `pyproject.toml` (extra `second-ocr`, run on Python 3.13: paddlepaddle has no 3.14 wheel); the model files are the ones PaddleOCR 3.7.0 downloads | A second, plain OCR of each page without a usable text layer (a page with one gives that text), on CPU, or on GPU with paddlepaddle-gpu 3.2.2 (cu126) in `make ocr-hf` and `make predict-docker`. LightOnOCR sometimes corrects a printed typo; when the issuer name, street or city Apertus read is not in this text, code takes the close match printed here | Apache-2.0 |

## Development only

We benchmarked these OCR models on 40 to 80 train invoices and did not keep them.

| Model | Revision | Licence |
| --- | --- | --- |
| [`lightonai/LightOnOCR-3-0.8B`](https://huggingface.co/lightonai/LightOnOCR-3-0.8B) | `36d8636925327c671bd8e479c517a004f7566bd9` | Apache-2.0 |
| [`ATH-MaaS/OvisOCR3`](https://huggingface.co/ATH-MaaS/OvisOCR3) | `5b252386ba615bd464a5a26597560eaba87dae5c` | Apache-2.0 |
| [`PaddlePaddle/PaddleOCR-VL-1.8`](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8) | `ca6cbfe01cd8f7a226fdc4d0fcfed35f81695e0f` | Apache-2.0 |
| [`nvidia/Nemotron-3.5-Parse`](https://huggingface.co/nvidia/Nemotron-3.5-Parse) | `ea2e1fe486bea3e7d0d505df9bafa4ad562407a0` | OpenMDW-1.1 |
| surya and marker, with [`datalab-to/surya-ocr-2.5-gguf`](https://huggingface.co/datalab-to/surya-ocr-2.5-gguf) | `bb8e8dc4ee1dd3609bf31b3f738d70589ffb7ec2` | Code Apache-2.0; weights OpenRAIL-M with revenue limits |
| indra, [`datalab-to/indra-ocr`](https://huggingface.co/datalab-to/indra-ocr) | `ae5a0df08d4c57303cc3dee2d52d29f9a24b788a` | Code Apache-2.0; weights OpenRAIL-M with revenue limits |
| [`opendatalab/MinerU2.5-Pro-2605-1.2B`](https://huggingface.co/opendatalab/MinerU2.5-Pro-2605-1.2B) | `08aaea840498d49ce16247b6263196cf02814885` | Weights Apache-2.0 on the Hub; the MinerU toolkit has its own licence with revenue terms |
| [`ibm-granite/granite-docling-258M`](https://huggingface.co/ibm-granite/granite-docling-258M), through docling | `cfc93c2fafd4b19bc7ea2f4206d4579d0ab9de6a` | Apache-2.0; docling MIT |
| Classic PaddleOCR: PP-OCRv5 mobile and server (detection and recognition) | latest on the Hub at the time | Apache-2.0 |
| Tesseract 5.5.0 | system package | Apache-2.0 |

Apertus v1.5 70B, [`swiss-ai/Apertus-v1.5-70B`](https://huggingface.co/swiss-ai/Apertus-v1.5-70B)
(`b212ebf8758bcd8200cc26b83a3f14759a94aa56`, served as `apertus-v1-5-70b`), was the second reader of
earlier versions: it confirmed failed sums, re-asked for a missing IBAN and read again after invalid JSON.

`apertus-v1-5-70b-thinking`, the reasoning variant of Apertus v1.5 70B on the gateway, runs a teammate's
pipeline (one call per invoice, code decides): the second submission, sub-v25, from branch
`nemali-qr-architecture` at `5ff8b69`, and the demo's second pipeline (`src/qr_pipeline`, a copy of that
code). `apertus-v1-5-8b-thinking` was probed while setting up and not used.

Coding assistants helped us write code, review it and analyse the train data during development.
None of them runs in the pipeline or sees an invoice at runtime.

| Assistant | Version | Role |
| --- | --- | --- |
| Claude (Anthropic) | `claude-opus-5-5`, `claude-fable-5-2` | Code, data analysis, code reviews |
| Codex (OpenAI) | `gpt-6.2-sol`, `gpt-6.2-astra` | Code reviews; a blind pass recovering the not_pay rules from train |
| Gemini (Google) | `gemini-3.8-flash` | Reviewed frames of the demo video |
