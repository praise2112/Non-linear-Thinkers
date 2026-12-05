"""Compare OCR text dirs with the current best train texts: how many differ, and do the scored values still appear?

Usage: [REF=<dir>] uv run python explore/fastocr/compare.py <name>=<dir> [...]  (REF replaces the best texts)
"""
import json
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "explore/ocr_bakeoff"))
from score import found, squash, true_forms  # noqa: E402

BEST_DIRS = [ROOT / "explore/out/ocr_bakeoff" / name for name in ("lighton4_hf", "heldout_lighton4", "fresh_lighton4")]


def forms_with_address(extraction):
    forms = true_forms(extraction)
    address = extraction["issuer"].get("address") or {}
    for field in ("zip", "city", "street"):
        if address.get(field):
            forms[field] = {squash(address[field])}
    return forms


def hits(texts, truth):
    return {(invoice_id, field): found(field, forms, texts.get(invoice_id, ""))
            for invoice_id, fields in truth.items() for field, forms in fields.items()}


def main():
    train = pd.read_csv(ROOT / "data/train.csv").set_index("id")
    truth = {invoice_id: forms_with_address(json.loads(row)) for invoice_id, row in train.extraction.items()}
    reference = [Path(os.environ["REF"])] if os.environ.get("REF") else BEST_DIRS
    best = {path.stem: path.read_text() for folder in reference for path in folder.glob("*.txt")}
    best_hits = hits(best, truth)
    print(f"best: {len(best)} texts, presence {sum(best_hits.values())}/{len(best_hits)}")
    for spec in sys.argv[1:]:
        name, folder = spec.split("=", 1)
        texts = {path.stem: path.read_text() for path in Path(folder).glob("*.txt")}
        variant_hits = hits(texts, truth)
        lost = sorted(key for key, hit in best_hits.items() if hit and not variant_hits[key])
        gained = sorted(key for key, hit in best_hits.items() if not hit and variant_hits[key])
        differ = sum(texts.get(invoice_id) != text for invoice_id, text in best.items())
        chars = sum(map(len, texts.values())) / max(len(texts), 1)
        print(f"{name}: {len(texts)} texts, {differ} differ from best, presence {sum(variant_hits.values())}/"
              f"{len(variant_hits)}, lost {len(lost)}, gained {len(gained)}, mean chars {chars:.0f}")
        for invoice_id, field in lost:
            print(f"   lost {invoice_id} {field}")
        for invoice_id, field in gained:
            print(f"   gained {invoice_id} {field}")


if __name__ == "__main__":
    main()
