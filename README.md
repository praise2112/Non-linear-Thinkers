**Live demo: <https://mud-rockband-bulge.ngrok-free.dev>**

# Hack Apertus Basel — Challenge Partner: Artificialy

`team name`

Template repository for [Hack Apertus](https://hackapertus.ch/) submissions.
Every project keeps the same layout, so organizers and judges find the same
things in the same place.

Submissions must use the v1.5 Apertus model family.
The submission must comply with the [HackApertus T&C](https://hackapertus.ch/terms-and-conditions) and the [model and challenge requirements](https://hackapertus.notion.site/basel-challenges-model-requirements)

## 🎯 The Challenge

**To Pay, or Not to Pay, that is the question.**

Elsinore Research AG, a fictional company in Basel, receives invoices from its vendors in
German, French, Italian and English, as PDFs, scans and phone photos. Some of them must not
be paid. Your system reads each invoice and answers two questions:

1. **What does it say?** Return the fields a payment needs, as structured data.
2. **Do we pay it?** Answer `pay` or `not_pay`.

You receive 400 invoices with their answers, 200 without, and the company's records. Your
answers for the 200 go to Kaggle as one CSV file, and the leaderboard ranks them by how well
you read times how well you decide.

| Where | What you find there |
| --- | --- |
| [The competition on Kaggle](https://www.kaggle.com/competitions/hackapertus-artificialy) | The story, the data, the format of a submission, how it is scored, the rules and the leaderboard |
| [challenge_description.md](challenge_description.md) | The deliverables, and what we judge beyond the leaderboard |
| [discord](https://discord.com/channels/1496448433265840189/1576926102708949062) | The Artificialy's challenge discord. |

## Run it

You need:

- the data in `data/` (`make install download-data`, see [Getting started](#getting-started));
- for the OCR step, an NVIDIA GPU with 16 GB or more and vLLM 0.34.0 on your `PATH`, kept out of
  the project environment: `uv tool install vllm==0.34.0`. Without a GPU here, run the model on
  another machine (below) and point `OCR_BASE_URL` at it;
- the Apertus gateway in `.env` (copy `.env.example`): `LLM_NAME` (the 8B reader), `LLM_BASE_URL`
  and `LLM_API_KEY`. A value set in `.env`
  wins over the same variable in the shell; an empty one leaves the shell's.

Then:

```shell
make ocr          # data/test/*.pdf -> .cache/ocr/test/<id>.txt
make second-ocr   # data/test/*.pdf -> .cache/ocr/test_paddle/<id>.txt (PP-OCRv6, CPU)
make qr           # data/test/*.pdf -> .cache/qr/test/<id>.json (payment QR codes, zxing-cpp)
make predict      # both texts -> submission.csv and submission.reasons.jsonl
```

`make predict` runs `make ocr`, `make second-ocr` and `make qr` first; each skips every invoice that already
has its output file. The second OCR is plain PP-OCRv6, or the PDF's own text layer on a page that has
one. It keeps printed typos that LightOnOCR
sometimes corrects, so the pipeline can restore the issuer name, street and city as printed.
`submission.csv` is the file for Kaggle. `submission.reasons.jsonl` holds, per invoice, the
extraction, the decision, Apertus's reason and the checks that fired. For train, set the paths,
then score:

```shell
make predict PDF_DIR=data/train OCR_DIR=.cache/ocr/train \
  SECOND_OCR_DIR=.cache/ocr/train_paddle SUBMISSION=train_submission.csv
make score PREDICTIONS=train_submission.csv
```

On a rented GPU (Hugging Face Jobs), with no GPU here: `hf auth login`, create a **private**
dataset repo, then run both OCR steps there and read the texts locally. The script refuses a
public dataset, uploads only this checkout's `src/` and the PDFs, and keeps the Apertus key here:

```shell
make ocr-hf HF_DATASET=<you>/<private dataset>   # one H200 job; both texts land in .cache/ocr/, the QR codes in .cache/qr/
make predict                                     # both texts and the QR codes exist, so nothing runs again
```

To OCR on another machine, serve the model there and pass its address:

```shell
vllm serve lightonai/LightOnOCR-3-4B --revision b71010f095dc3735de7ee6b9969bff8f8f50b39a \
  --trust-remote-code --max-model-len 12288 --gpu-memory-utilization 0.85 \
  --limit-mm-per-prompt '{"image": {"count": 1, "width": 2048, "height": 2048}}' \
  --default-chat-template-kwargs '{"enable_thinking": false}'
make ocr OCR_BASE_URL=http://<that machine>:8000/v1
```

Reruns are reproducible. Every Apertus answer is saved in `.cache/apertus/<hash>.json`, keyed
by a hash of the whole request (model, prompt, invoice text, schema, settings), and calls run at
temperature 0. A rerun on the same OCR text reads the saved answers and makes no gateway call;
an answer with no valid JSON is saved too, so the repair request that follows it repeats as well. An invoice
the pipeline still cannot read gets `not_pay`, with the error as its reason, and the run goes on.
Keep `.cache/ocr/` too: the OCR also runs at temperature 0, but GPU batching can change a
character now and then.

`make reproduce` rebuilds our uploaded submission (sub-v23) byte for byte with no gateway call and
checks its sha256. `reproduce/` holds its inputs: the two OCR texts and the QR codes of the 200 test
invoices, and the 655 Apertus answers the run reads. It needs `data/elsinore.sqlite` from
`make download-data`, and no GPU.

How it works:

1. OCR: each PDF page is rendered at 300 dpi, shrunk to 2048 px on its longest edge, and
   transcribed by LightOnOCR-3 4B.
2. Extraction: Apertus 8B copies each field as the invoice prints it; code parses the amounts
   and dates.
3. Code checks the extraction against the text: a UID garbled by the OCR is taken from the text,
   and a number printed only as an order or customer number is dropped. When a field contradicts
   the text, Apertus is asked again on just the relevant lines: an invoice number that came back
   as a label word or an order number, a missing UID, a currency the
   invoice never prints, a country that contradicts the postal prefix, a due date printed only as
   payment terms (code adds the days), an issuer address that is Elsinore's own (the buyer), and a
   missing IBAN (asked once more with the IBAN-shaped strings the lines print, if the answer is null).
4. PP-OCRv6 reads the pages again (a page with a text layer gives that text instead). When the issuer name, street or city is not in its text, code
   takes its closest spelling, because LightOn can correct a typo the invoice prints.
5. Apertus 8B reads the totals block; code checks that the lines add up. When they do not, the 8B
   is shown its first answer and checks each value against the invoice before the failure counts.
6. Code checks the invoice against the company records in `data/elsinore.sqlite`.
   It also compares the payment QR code (Swiss QR-bill or EPC) with the IBAN, amount, currency and
   reference read, when both OCR texts print the value read. The QR code never fills a field.
   When the texts print two or more valid IBANs, the one read must be the vendor's on file or the
   one in the QR code, so a line telling the model to pay another account cannot redirect the payment.
7. Apertus 8B decides `pay` or `not_pay` from the extraction and the checks, and gives a reason.
   Any answer without valid JSON is asked once more, with a note asking for one complete JSON object.

[docs/rules.md](docs/rules.md) lists every rule code applies to Apertus output, with what it
changes on the 400 train invoices.

[docs/experiments.md](docs/experiments.md) lists every version and experiment we measured, with
its scores on each train split and on the Kaggle public board, and how we measured them.

[MODELS.md](MODELS.md) lists every model we used, with its revision, role and licence.

## Run on new PDFs (one command, on-prem)

One Docker image holds every step: vLLM 0.34.0 serving LightOnOCR, PP-OCRv6 on the GPU, and the
pipeline. Point it at a folder of PDFs:

```shell
make predict-docker PDF_DIR=<folder of PDFs> OUT=<output folder>
```

It builds the image the first time, then writes `<output folder>/submission.csv` and
`submission.reasons.jsonl` for the PDFs of that folder only. You need:

- an NVIDIA GPU with 12 GB or more, its driver, and Docker with the NVIDIA container runtime;
- `.env` as in [Run it](#run-it); it is mounted at run time, never copied into the image;
- `data/elsinore.sqlite`, the company records (`RECORDS=<path>` to take it from elsewhere);
- network access only to the Apertus endpoint, and on the first run to Hugging Face (LightOnOCR
  and PP-OCRv6 weights), and for the build to Docker Hub, PyPI and PaddlePaddle's package index.

The defaults fit a 16 GB GPU. On a 12 GB GPU, give vLLM more of the card and fewer requests at
once: `OCR_SERVE_ARGS='--gpu-memory-utilization 0.95 --max-num-seqs 4'`. These arguments override
the defaults in `src/invoice_pipeline/ocr.py`; `make ocr` takes them too.

Two folders persist between runs. `MODEL_CACHE` (default `~/.cache/invoice-pipeline-models`)
holds the weights and vLLM's compiled kernels, so they download and build once. `CACHE` (default
`.cache`) holds the OCR texts and the saved Apertus answers, so a rerun on the same PDFs makes no
OCR and no gateway call.

Apertus can run on your own servers instead of the gateway: serve `swiss-ai/Apertus-v1.5-8B` and
`swiss-ai/Apertus-v1.5-70B` with vLLM and set `LLM_BASE_URL` to that server.

For an air-gapped machine, run the command once on a connected machine (one PDF is enough), then
copy the image (`docker save invoice-pipeline`, `docker load` there) and the `MODEL_CACHE`
folder across, and add `HF_HUB_OFFLINE=1` to `.env`.

## Watch one invoice go through (demo page)

`make demo` serves a page on port 8000 (`DEMO_PORT`). Drop an invoice PDF on it and each stage
shows up as it finishes, with its time: OCR text, second text, QR code, the Apertus reads and
re-asks, the code checks with their rule codes and evidence, and Apertus's decision with its
reason. Each field sits next to the OCR line that prints it. The page runs the same code as
`make predict`, so it gives the same answers for the same texts.

- Live: `make demo OCR_BASE_URL=http://127.0.0.1:8017/v1` with LightOnOCR served there (`make ocr`
  shows the settings). PP-OCRv6 stays loaded in `SECOND_PYTHON` for the whole session.
- Replay, no GPU and no gateway call: `make demo OCR_DIR=<texts> SECOND_OCR_DIR=<texts>` takes
  the OCR texts by PDF name and answers only from the saved Apertus answers in `CACHE`, so it
  replays invoices that ran before.

"What if a part is off?" switches one or more parts off and runs the same invoice again, next to
the full run: PP-OCRv6, the QR code, the totals read, the re-asks, the company records, the
two-IBAN check, or the Apertus decision (code then decides: not_pay if any check failed). The page
lists the fields and checks that changed and whether the verdict flipped. A switched-off call or
rule is skipped only for that run; `make predict` always runs every part.

The decision toggle picks who decides. "Code decides, Apertus explains holds" is the page's
default and the fast one: code pays an invoice when every check passes, without a decision call,
and asks Apertus only to word why a held invoice is held; Apertus cannot turn a hold into pay.
"Apertus decides (as submitted)" runs the decision exactly as `make predict` does.

Hovering a field draws a box around the line that prints it on the page image. Boxes come from
the PDF text layer, or from PP-OCRv6 on scanned pages when it runs live; replay has no boxes for
scans, and a field whose text matches no line gets no box.

The header also switches to a teammate's pipeline, the second submission (`src/qr_pipeline`, copied
from branch `nemali-qr-architecture` at `5ff8b69`): one Apertus 70B Thinking call extracts the
fields and VAT rows, code reconciles them with the printed text, a Swiss QR-bill overrides the payment
fields, the checks run, at most one reread follows, and code decides. It always calls the gateway
live, never from saved answers. The switches that have a counterpart in it (second text, QR code,
reread, company records) work there too; the others are greyed out with the reason.

## 🔧 Resources & Tools

Check our resources & tools page for detailed information:
[Resources & Tools](https://hackapertus.notion.site/basel-resources-tools)

| Models           | URL                                      |
|------------------|------------------------------------------|
| Apertus v1.5 8B  | [huggingface.co/swiss-ai/Apertus-v1.5-8B](https://huggingface.co/swiss-ai/Apertus-v1.5-8B)  |
| Apertus v1.5 70B | [huggingface.co/swiss-ai/Apertus-v1.5-70B](https://huggingface.co/swiss-ai/Apertus-v1.5-70B) |

## The structure

Keep the files and directories as shown below — don't rename or move them.

| Path | What it is |
| --- | --- |
| `README.md` | The submission requirements |
| `technical_report.md` | The deeper write-up: architecture, evaluation, limitations |
| `challenge_description.md` | Complete Challenge description incl. deliverables |
| `LICENSE` | Apache-2.0 |
| `src/` | Your code |
| `utils/` | What we give you to start from: the model of an extraction and the scoring code |
| `tests/` | The tests of `utils/`, which `make test` runs |
| `pyproject.toml`, `uv.lock` | The Python environment, managed with [uv](https://docs.astral.sh/uv/) |
| `Makefile` | The commands; `make help` lists them |
| `data/` | The data of the competition, on your machine only: Git ignores it |

## Environment

- Include instructions for running the project in your technical report.
- Use the following environment variables:
```
LLM_NAME — name and version of the model
LLM_BASE_URL — endpoint base URL
LLM_API_KEY — your API key
```

## 📦 Submission Requirements & Deliverables

The submission must:
1. follow the template repo and include all prerequisite files and definitions
2. run end-to-end when judges try to run it

### Git repo (URL)
- Create your repo from this template (**Use this template**).
- Keep the layout as it is: don't rename or move its files.
- Set the repo to PUBLIC (Settings --> Collaborators --> Manage Visibility)
- Submit the URL of YOUR Git repo.

### Technical Report (pdf)
- Update [technical_report.md](technical_report.md) in this repository with all the details for your submission.
- Upload a pdf of your technical report to the root of the repo, named as `TeamName_Report.pdf`.
- Format: pdf, max. 6 pages w/o references
- Submit the pdf of the technical report.

### Demo video (URL)
- Max. 2 min demo video of your prototype
- Add the link to the **Demo** field at the top of [technical_report.md](technical_report.md)
- Submit the URL of the video.

### Pitch deck (pdf)
- Max. 10 slides

## Getting started

You need `make` and `curl`, which most machines have. If yours does not:

| System | How to get them |
| --- | --- |
| Debian, Ubuntu | `sudo apt install make curl` |
| macOS | `xcode-select --install` |
| Windows | Work inside [WSL](https://learn.microsoft.com/en-us/windows/wsl/install), then as on Ubuntu |

1. Click **Use this template** to create your own repository, and clone it.
2. Run `make install`. It installs [uv](https://docs.astral.sh/uv/) if you do not have it,
   then the environment into `.venv`. Add what you need with `uv add <package>`.
3. Join [the competition on Kaggle](https://www.kaggle.com/competitions/hackapertus-artificialy) and accept its rules. Then run `make download-data`, which
   downloads the data into `data/`. It needs [your Kaggle API token](#your-kaggle-api-token);
   without one, download the data from the competition's Data tab and unzip it into `data/`.
4. Write your code in `src/`. A module or a package you put there, and `utils`, can be
   imported from anywhere in the environment.
5. Score your answers on train with `make score`, then submit the ones for test on Kaggle.

### Your Kaggle API token

`make download-data` downloads the data with Kaggle's command line tool, which acts as your
Kaggle account and so needs a token of yours.

1. Open <https://www.kaggle.com/settings/api> and click **Generate New Token**, under
   **API**. Copy the token Kaggle shows.
2. Save it in the file the tool reads:

   ```shell
   mkdir -p ~/.kaggle
   echo "<your token>" > ~/.kaggle/access_token
   chmod 600 ~/.kaggle/access_token
   ```

   To keep it out of a file, set it in the terminal you work in instead:
   `export KAGGLE_API_TOKEN="<your token>"`.
3. Run `make download-data`.

The token is a password to your account: keep it out of your repository. If the download
answers `403 Forbidden`, your account has not joined the competition and accepted its rules.

## 🧰 Utilities

`utils/` holds the code Kaggle scores a submission with, so that you start from the model
of an answer instead of writing it, and measure yourself before you submit.

| Module | What it holds |
| --- | --- |
| `constants.py` | The columns of a submission, the values of a currency, a country and a decision, the fields that are scored and their weights |
| `models.py` | `InvoiceExtraction`, the model of an extraction, a prediction, a ground truth and the scores |
| `metric.py` | How a submission is read and scored |
| `score.py` | The command behind `make score` |
| `logging_setup.py` | `setup_logger`, the logging of a run: to the console, and to a file when you give it a directory |


### The model of an extraction

`InvoiceExtraction` is the extraction as a Pydantic model, with the fields and the types the
scoring reads.

```python
import pandas as pd

from utils.models import InvoiceExtraction

# What to ask the model for, as a JSON Schema.
schema = InvoiceExtraction.model_json_schema()

# Read an answer of the model; a value of the wrong type raises a ValidationError.
extraction = InvoiceExtraction.model_validate_json('{"number": "00015", "total": 204.31}')

# Write the rows of a submission. pandas doubles the quotes of the JSON for you.
row = {"id": "doc-0123456789ab", "extraction": extraction.model_dump_json(), "disposition": "pay"}
pd.DataFrame([row]).to_csv("submission.csv", index=False)
```

### Your scores on train

Kaggle returns one number per submission. On train you have the answers, so you can see
the two scores that number is made of.

```shell
make score PREDICTIONS=train_submission.csv
```

`train_submission.csv` is a file of your own, with the columns of `submission.csv` and your
predictions for invoices of train. Every invoice of train is scored, and one the file does
not hold scores 0. To score only the invoices the file holds, and so keep a part of train
aside, add `ONLY_SUBMITTED=true`. The command logs the extraction score, the
classification score and their product, and warns of the rows it
could not read. To see each value it could not read, run it with `-v`:
`uv run python -m utils.score -v train_submission.csv data/train.csv`.

## License

All Hack Apertus projects are open-sourced. Please check our Terms & Conditions for specific licensing details (6. What you build is open source): https://hackapertus.ch/terms-and-conditions

## Support

### FAQ
💡 https://hackapertus.ch/faq

### Contact

💬 In case you have questions, join the conversation on Discord. Alternatively, send an email to “hello@hackapertus.ch”.
