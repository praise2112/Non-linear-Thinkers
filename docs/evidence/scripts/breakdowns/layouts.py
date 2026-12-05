"""Layout families: language, capture kind (digital, flat scan, photo), QR-bill, label vocabulary, country line."""
import re

import numpy as np
import pandas as pd
from PIL import Image

from common import OUT, ROOT, load_truth, ocr_text

pd.set_option("display.width", 250, "display.max_rows", 500, "display.max_colwidth", 160)
LANGUAGE_WORDS = {
    "DE": r"\b(rechnung|faktura|zahlbar|betrag|mwst|lieferschein)\b", "FR": r"\b(facture|montant|échéance|tva)\b",
    "IT": r"\b(fattura|importo|scadenza|pagabile|iva)\b", "EN": r"\b(invoice|amount|due|vat)\b",
}
COUNTRY_WORDS = r"schweiz|suisse|svizzera|switzerland|deutschland|germany|allemagne|italia|italy|france|luxemb|ireland|portugal|" \
                r"greece|hellas|belgi|nederland|netherlands|österreich|austria|san marino|liechtenstein"


def capture(invoice_id):
    """Border colour and contrast of the first page: a dark or coloured border means a photo on a surface."""
    image = np.asarray(Image.open(ROOT / f"explore/explorer/img/{invoice_id}.jpg").convert("RGB"), dtype=float)
    page = image[: min(image.shape[0], 1300)]
    border = np.concatenate([page[:25].reshape(-1, 3), page[:, :25].reshape(-1, 3), page[:, -25:].reshape(-1, 3)])
    gray = page.mean(axis=2)
    return {"border_brightness": border.mean(), "border_colour": (border.max(axis=1) - border.min(axis=1)).mean(),
            "paper_brightness": np.percentile(gray, 90), "ink_contrast": np.percentile(gray, 90) - np.percentile(gray, 1)}


def main():
    truth = load_truth().merge(pd.read_csv(ROOT / "explore/out/qr_check.csv")[["id", "qr_found"]], on="id")
    rows = []
    for row in truth.itertuples():
        text = ocr_text(row.id)
        counts = {language: len(re.findall(pattern, text, re.IGNORECASE)) for language, pattern in LANGUAGE_WORDS.items()}
        zip_city = re.search(rf"([A-Z]{{1,3}}-)?{re.escape(row.zip)}\s+\S+[^\n]*\n\s*([^\n]*)", text)
        country_line = bool(zip_city and re.search(COUNTRY_WORDS, zip_city.group(2), re.IGNORECASE))
        prefix = bool(re.search(rf"\b[A-Z]{{1,3}}-{re.escape(row.zip)}", text))
        record = {"id": row.id, "language": max(counts, key=counts.get) if max(counts.values()) else "?",
                  "country_shown": "word" if country_line else "zip prefix only" if prefix else "neither found",
                  "ocr_chars": len(text), **capture(row.id)}
        record["capture"] = "digital" if row.has_text else "photo" if record["border_brightness"] < 200 or record["border_colour"] > 25 else "flat scan"
        rows.append(record)
    out = truth[["id", "pages", "qr_found", "country", "currency", "disposition"]].merge(pd.DataFrame(rows), on="id")
    out.to_csv(OUT / "layouts.csv", index=False)
    print(out.capture.value_counts())
    print(pd.crosstab(out.language, out.capture, margins=True))
    print(pd.crosstab(out.language, out.country))
    print(pd.crosstab(out.capture, out.qr_found))
    print("QR-bill by country:", pd.crosstab(out.country == "CH", out.qr_found).to_dict())
    print(out.groupby("capture")[["border_brightness", "paper_brightness", "ink_contrast", "ocr_chars"]].describe().T.to_string())
    print(pd.crosstab(out.country_shown, out.country == "CH"))
    print("neither:", out[out.country_shown == "neither found"].id.head(8).tolist())
    hard = out[out.capture != "digital"].sort_values("ink_contrast")
    print("lowest contrast:", hard.head(12)[["id", "capture", "ink_contrast", "paper_brightness", "ocr_chars"]].to_string())
    print("darkest paper:", hard.sort_values("paper_brightness").head(8)[["id", "capture", "paper_brightness"]].to_string())
    forms = pd.read_csv(OUT / "printed_forms.csv").merge(out[["id", "capture"]], on="id")
    forms["missed"] = forms[["total_forms", "issued_on_forms", "due_on_forms"]].isna().sum(axis=1) + \
        (forms.iban_form == "not found") + (forms.uid_suffix == "not found") + (forms.reference_form == "not found")
    print("tesseract misses (of 6 true values) by capture kind:")
    print(forms.groupby("capture").missed.describe())
    print("worst:", forms.sort_values("missed", ascending=False).head(15)[["id", "capture", "missed"]].to_string())


if __name__ == "__main__":
    main()
