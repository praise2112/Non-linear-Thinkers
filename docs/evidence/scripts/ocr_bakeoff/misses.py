"""Print per-field photo scores and, for each miss, the true value next to the closest OCR text.

Usage: uv run python explore/ocr_bakeoff/misses.py <dir of <id>.txt> [capture, default photo]
"""
import difflib
import json
import sys
from pathlib import Path

import pandas as pd

from score import ROOT, found, squash, true_forms


def nearest_window(value, text):
    """The span of the OCR text, about as long as the value, that best matches it after squashing."""
    target, haystack = squash(value), squash(text)
    best = max(range(max(len(haystack) - len(target), 0) + 1),
               key=lambda start: difflib.SequenceMatcher(None, target, haystack[start:start + len(target) + 2]).ratio())
    return haystack[best:best + len(target) + 2]


def main():
    folder, capture = Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "photo"
    sample = pd.read_csv(ROOT / "explore/out/ocr_bakeoff_sample.csv")
    train = pd.read_csv(ROOT / "data/train.csv").set_index("id")
    rows = []
    for invoice_id in sample[sample.capture == capture].id:
        text = (folder / f"{invoice_id}.txt").read_text()
        for field, forms in true_forms(json.loads(train.loc[invoice_id, "extraction"])).items():
            rows.append({"id": invoice_id, "field": field, "hit": found(field, forms, text),
                         "true": sorted(forms)[0], "text": text})
    scores = pd.DataFrame(rows)
    print(scores.groupby("field").hit.mean().round(2).sort_values().to_string())
    for miss in scores[~scores.hit].itertuples():
        print(f"{miss.id} {miss.field:12} true={miss.true!r:40} ocr={nearest_window(miss.true, miss.text)!r}")


if __name__ == "__main__":
    main()
