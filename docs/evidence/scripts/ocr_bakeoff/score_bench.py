"""Field presence on an ids csv (id, capture) with score.py's own matching: per field, per capture, overall."""
import json
import sys

import pandas as pd

sys.path.insert(0, "explore/ocr_bakeoff")
from score import found, true_forms  # noqa: E402

ids = pd.read_csv(sys.argv[1])
train = pd.read_csv("data/train.csv").set_index("id")
rows = []
for spec in sys.argv[2:]:
    name, folder = spec.split("=", 1)
    for invoice in ids.itertuples():
        try:
            text = open(f"{folder}/{invoice.id}.txt").read()
        except FileNotFoundError:
            text = ""
        for field, forms in true_forms(json.loads(train.loc[invoice.id, "extraction"])).items():
            rows.append({"ocr": name, "capture": invoice.capture, "field": field, "hit": found(field, forms, text),
                         "has_text": bool(text)})
scores = pd.DataFrame(rows)
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)
table = scores.pivot_table(index="ocr", columns="field", values="hit", aggfunc="mean").round(3)
table["all"] = scores.groupby("ocr").hit.mean().round(3)
print(table)
print(scores.pivot_table(index="ocr", columns="capture", values="hit", aggfunc="mean").round(3))
print(scores.groupby("ocr").has_text.mean().rename("docs with text"))
