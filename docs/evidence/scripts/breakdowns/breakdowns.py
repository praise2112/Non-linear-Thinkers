"""Score the blind run (row 17) and the final run (row 53) by invoice trait, by field and by not_pay reason.

Usage, from the repository root (data/train.csv from `make download-data`):
    uv run python docs/evidence/scripts/breakdowns/breakdowns.py
Writes slices.csv, fields.csv and notpay_recall.csv into docs/evidence/studies/breakdowns/.
"""

from pathlib import Path

import pandas as pd

from utils.metric import Scorer, SubmissionReader

RUNS = Path("docs/evidence/runs")
STUDY = Path("docs/evidence/studies/breakdowns")
TRAITS = ["capture", "language", "currency", "pages", "vendor_in_bench80"]


def read_predictions(csv_path):
    table = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    return {prediction.id: prediction for prediction in SubmissionReader.read_predictions(table)}


def score(truths, predictions, invoice_ids):
    """Leaderboard scores and miss counts of the predictions on these invoices."""
    pairs = [(truths[i], predictions[i]) for i in invoice_ids]
    run_score = Scorer.run([t for t, _ in pairs], [p for _, p in pairs], True)
    field_misses = sum(score < 1 for t, p in pairs
                       for score in Scorer.score_extraction(t.extraction, p.extraction).field_scores.values())
    return {"invoices": len(pairs), "leaderboard": round(run_score.leaderboard_score, 4),
            "extraction": round(run_score.extraction_score, 4),
            "classification": round(run_score.classification_score, 4),
            "wrong_decisions": sum(t.disposition is not p.disposition for t, p in pairs),
            "field_misses": field_misses}


def main():
    truth_table = pd.read_csv("data/train.csv", dtype=str, keep_default_na=False)
    truths = {truth.id: truth for truth in SubmissionReader.read_ground_truths(truth_table)}
    invoices = pd.read_csv(STUDY / "invoices.csv").set_index("id")
    blind = read_predictions(RUNS / "17-fresh201-blind/fresh201.csv")
    final = read_predictions(RUNS / "53-sub-v23/train400.csv")
    fresh = list(blind)
    runs = {"blind f201": (blind, fresh), "final f201": (final, fresh), "final t400": (final, list(final))}

    slices = []
    for run, (predictions, ids) in runs.items():
        slices.append({"trait": "all", "value": "all", "run": run, **score(truths, predictions, ids)})
        for trait in TRAITS:
            for value, group in invoices.loc[ids].groupby(trait):
                slices.append({"trait": trait, "value": value, "run": run,
                               **score(truths, predictions, list(group.index))})
    pd.DataFrame(slices).to_csv(STUDY / "slices.csv", index=False)

    fields = {}
    for run, (predictions, ids) in runs.items():
        per_invoice = [Scorer.score_extraction(truths[i].extraction, predictions[i].extraction).field_scores
                       for i in ids]
        fields[run] = {field.value: round(sum(s[field] for s in per_invoice) / len(ids), 4)
                       for field in per_invoice[0]}
    pd.DataFrame(fields).rename_axis("field").sort_values("blind f201").to_csv(STUDY / "fields.csv")

    recall = []
    reasons = invoices.reasons.dropna().str.split(";").explode()
    for reason in reasons.unique():
        row = {"reason": reason}
        for run, (predictions, ids) in runs.items():
            held = [i for i in reasons[reasons == reason].index if i in set(ids)]
            caught = sum(predictions[i].disposition == "not_pay" for i in held)
            row[run] = f"{caught}/{len(held)}"
        recall.append(row)
    row = {"reason": "pay (left unheld)"}
    for run, (predictions, ids) in runs.items():
        pay = [i for i in ids if truths[i].disposition == "pay"]
        row[run] = f"{sum(predictions[i].disposition == 'pay' for i in pay)}/{len(pay)}"
    recall.append(row)
    pd.DataFrame(recall).to_csv(STUDY / "notpay_recall.csv", index=False)
    print(pd.DataFrame(slices).to_string(), pd.DataFrame(fields).to_string(), pd.DataFrame(recall).to_string(),
          sep="\n\n")


if __name__ == "__main__":
    main()
