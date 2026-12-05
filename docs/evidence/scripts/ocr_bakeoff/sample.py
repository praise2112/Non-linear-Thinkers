"""Pick the 40 train invoices for the OCR bake-off; write explore/out/ocr_bakeoff_sample.csv."""
import ast
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
TESSERACT_MISREADS = [
    "doc-01923a4d70d5", "doc-17fc406d00c7", "doc-c73c9b743a13", "doc-cbc2b69c6550",
    "doc-d5c0af6a6540", "doc-dd408853cb28", "doc-e96d0496acc1",
]
PER_CAPTURE = {"photo": 16, "flat scan": 16, "digital": 8}
MULTI_RATE = 6


def main():
    layouts = pd.read_csv(ROOT / "explore/out/fable/layouts.csv")
    features = pd.read_csv(ROOT / "explore/out/test_survey_features.csv").query("split == 'train'")
    rates = features.set_index("id").rates.map(ast.literal_eval)
    layouts["rate_count"] = layouts.id.map(lambda i: len({r / 10 if r > 25 else r for r in rates[i]}))
    redactions = pd.read_csv(ROOT / "explore/out/fable/redactions.csv").set_index("id").has_bar
    layouts["redacted"] = layouts.id.map(redactions)

    chosen = set(TESSERACT_MISREADS)
    multi_rate = layouts[(layouts.rate_count > 1) & ~layouts.id.isin(chosen)]
    chosen |= set(multi_rate.sample(MULTI_RATE, random_state=0).id)
    for capture, quota in PER_CAPTURE.items():
        pool = layouts[(layouts.capture == capture) & ~layouts.id.isin(chosen)]
        missing = quota - layouts[layouts.id.isin(chosen) & (layouts.capture == capture)].shape[0]
        shuffled = pool.sample(frac=1, random_state=0)
        balanced = shuffled.assign(turn=shuffled.groupby("language").cumcount()).sort_values("turn", kind="stable")
        chosen |= set(balanced.head(max(missing, 0)).id)

    sample = layouts[layouts.id.isin(chosen)].assign(tesseract_misread=lambda d: d.id.isin(TESSERACT_MISREADS))
    columns = ["id", "capture", "language", "pages", "qr_found", "currency", "rate_count", "redacted",
               "tesseract_misread", "disposition"]
    sample[columns].sort_values("id").to_csv(ROOT / "explore/out/ocr_bakeoff_sample.csv", index=False)
    for column in ["capture", "language", "qr_found", "rate_count", "redacted", "disposition"]:
        print(sample[column].value_counts().to_dict())
    print(len(sample))


if __name__ == "__main__":
    main()
