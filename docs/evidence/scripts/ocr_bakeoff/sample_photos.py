"""Pick 40 more train photos outside the main sample; write explore/out/ocr_bakeoff_photos.csv."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
COUNT = 40


def main():
    layouts = pd.read_csv(ROOT / "explore/out/fable/layouts.csv")
    taken = set(pd.read_csv(ROOT / "explore/out/ocr_bakeoff_sample.csv").id)
    pool = layouts[(layouts.capture == "photo") & ~layouts.id.isin(taken)].sample(frac=1, random_state=1)
    balanced = pool.assign(turn=pool.groupby(["language", "disposition"]).cumcount()).sort_values("turn", kind="stable")
    photos = balanced.head(COUNT)
    columns = ["id", "capture", "language", "pages", "qr_found", "currency", "disposition"]
    photos[columns].sort_values("id").to_csv(ROOT / "explore/out/ocr_bakeoff_photos.csv", index=False)
    for column in ["language", "disposition", "pages"]:
        print(photos[column].value_counts().to_dict())


if __name__ == "__main__":
    main()
