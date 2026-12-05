"""Per-field extraction accuracy of a predictions CSV on train, overall and by capture kind.

Usage: uv run python explore/field_report.py <predictions.csv> [--misses FIELD]
"""
import argparse
import json
from pathlib import Path

import pandas as pd
from utils.metric import Scorer
from utils.models import InvoiceExtraction

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--misses", help="print true vs predicted for this field")
    args = parser.parse_args()
    predictions = pd.read_csv(args.predictions).set_index("id")
    train = pd.read_csv(ROOT / "data/train.csv").set_index("id")
    capture = pd.read_csv(ROOT / "explore/out/fable/layouts.csv").set_index("id").capture

    rows = []
    for invoice_id, row in predictions.iterrows():
        true = InvoiceExtraction.model_validate_json(train.loc[invoice_id, "extraction"])
        predicted = InvoiceExtraction.model_validate_json(row.extraction)
        scores = Scorer.score_extraction(true, predicted)
        for field, score in scores.field_scores.items():
            rows.append({"id": invoice_id, "capture": capture[invoice_id], "field": field.value, "score": score,
                         "true": json.dumps(Scorer._read_field(true, field), default=str, ensure_ascii=False),
                         "predicted": json.dumps(Scorer._read_field(predicted, field), default=str, ensure_ascii=False)})
    scores = pd.DataFrame(rows)
    table = scores.pivot_table(index="field", columns="capture", values="score", aggfunc="mean")
    table["all"] = scores.groupby("field").score.mean()
    print(table.round(2).sort_values("all"))
    if args.misses:
        for miss in scores[(scores.field == args.misses) & (scores.score < 1)].itertuples():
            print(f"{miss.id} [{miss.capture}] true={miss.true[:120]}  predicted={miss.predicted[:120]}")


if __name__ == "__main__":
    main()
