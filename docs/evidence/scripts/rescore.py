"""Score every train predictions CSV under docs/evidence/runs and write score.txt next to it.

Usage, from the repository root (data/train.csv from `make download-data`):
    uv run python docs/evidence/scripts/rescore.py [--truth data/train.csv] [--runs docs/evidence/runs]
Each CSV is scored like `make score PREDICTIONS=<csv> ONLY_SUBMITTED=true`. Test files
(test_submission.csv) are skipped: their answers are not public.
"""

import argparse
from pathlib import Path

import pandas as pd

from utils.metric import Scorer, SubmissionReader


def score_line(csv_path, ground_truths):
    table = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    run_score = Scorer.run(ground_truths, SubmissionReader.read_predictions(table), True)
    return (f"{csv_path.name}: {run_score.invoice_count} invoices, leaderboard {run_score.leaderboard_score:.4f}, "
            f"extraction {run_score.extraction_score:.4f}, classification {run_score.classification_score:.4f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--truth", default="data/train.csv")
    parser.add_argument("--runs", default="docs/evidence/runs")
    arguments = parser.parse_args()
    truth_table = pd.read_csv(arguments.truth, dtype=str, keep_default_na=False)
    ground_truths = SubmissionReader.read_ground_truths(truth_table)
    for folder in sorted(Path(arguments.runs).iterdir()):
        predictions = [p for p in sorted(folder.glob("*.csv")) if p.name != "test_submission.csv" and "ids" not in p.stem]
        if not predictions:
            continue
        lines = [score_line(p, ground_truths) for p in predictions]
        (folder / "score.txt").write_text("\n".join(lines) + "\n")
        print(folder.name, *lines, sep="\n  ")


if __name__ == "__main__":
    main()
