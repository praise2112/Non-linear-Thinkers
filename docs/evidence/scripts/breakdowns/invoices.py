"""Write studies/breakdowns/invoices.csv: one row per train invoice with the traits the breakdowns group by.

Usage, from the repository root, with our working folder in WORKSPACE:
    uv run python docs/evidence/scripts/breakdowns/invoices.py
Inputs: layouts.csv from layouts.py (capture kind, language, pages), rule_flags.csv from
rule_checks.py (record checks on the true fields), data/train.csv and the split files of row 53.
"""

import json
import os
import re
from pathlib import Path

import pandas as pd

REASONS = ["uid_missing", "uid_unknown", "number_missing", "total_missing", "iban_missing",
           "already_paid", "blacklisted", "iban_mismatch", "iban_checksum"]
SPLITS = ["bench80", "heldout119", "fresh201"]


def vendor(extraction, vendor_key):
    """The vendor id in the records, else the printed UID, else the lowercased name."""
    if pd.notna(vendor_key):
        return f"record {int(vendor_key)}"
    uid = re.sub(r"\W", "", extraction["issuer"].get("uid") or "").upper()
    return f"uid {uid}" if uid else f"name {(extraction['issuer'].get('name') or '').strip().lower()}"


def main():
    workspace = Path(os.environ["WORKSPACE"])
    layouts = pd.read_csv(workspace / "explore/out/fable/layouts.csv").set_index("id")
    flags = pd.read_csv(workspace / "explore/out/rule_flags.csv").set_index("id")
    train = pd.read_csv("data/train.csv").set_index("id")
    runs = Path("docs/evidence/runs/53-sub-v23")
    split_of = {invoice_id: split for split in SPLITS for invoice_id in pd.read_csv(runs / f"{split}.csv").id}

    rows = []
    for invoice_id, truth in train.iterrows():
        extraction = json.loads(truth.extraction)
        reasons = [r for r in REASONS if flags.loc[invoice_id, r]] if truth.disposition == "not_pay" else []
        if truth.disposition == "not_pay" and not reasons:
            reasons = ["other"]
        rows.append({"id": invoice_id, "split": split_of[invoice_id], "disposition": truth.disposition,
                     "capture": layouts.loc[invoice_id, "capture"], "language": layouts.loc[invoice_id, "language"],
                     "currency": extraction["currency"] or "none", "pages": int(layouts.loc[invoice_id, "pages"]),
                     "vendor": vendor(extraction, flags.loc[invoice_id, "vendor_key"]), "reasons": ";".join(reasons)})
    invoices = pd.DataFrame(rows)
    bench_vendors = set(invoices[invoices.split == "bench80"].vendor)
    invoices["vendor_in_bench80"] = invoices.vendor.isin(bench_vendors)
    out = Path("docs/evidence/studies/breakdowns/invoices.csv")
    invoices.drop(columns="vendor").to_csv(out, index=False)
    print(f"wrote {out}: {len(invoices)} invoices")


if __name__ == "__main__":
    main()
