"""Replay a proposed control on saved outputs, with no gateway call: several IBANs printed and the one read unconfirmed.

The control fails when the invoice texts print two or more distinct IBANs that pass mod-97, and the IBAN read is
neither the vendor's IBAN on file nor an IBAN in a decoded QR code.
Usage: explore/wt_deploy/.venv/bin/python explore/robust/fix_check.py
"""
import csv
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "explore/wt_deploy/src"), str(ROOT / "explore/wt_deploy")]

from invoice_pipeline.extraction import PRINTED_IBAN  # noqa: E402
from invoice_pipeline.printed import compact, iban_checksum_ok  # noqa: E402

OUT = ROOT / "explore/out/robust"
TRAIN_SECOND = ROOT / "explore/out/submissions/upload_sub-v23/second_ocr_train"
TRAIN_QR = ROOT / "explore/out/submissions/upload_sub-v23/qr_train"
EXPERIMENTS = {
    "baseline": ROOT / "explore/out/fastocr/best400",
    "ocr_a100_base": ROOT / "explore/out/fastocr/jobs/fastocr-base-204243/jobs/fastocr-base-204243/out/ocr",
    "ocr_a100_retry": ROOT / "explore/out/fastocr/jobs/fastocr-conc64_tuned_retry-211640/jobs/fastocr-conc64_tuned_retry-211640/out/ocr",
    "ocr_a100_spec": ROOT / "explore/out/spec/dl/jobs/spec-235708/out/spec400",
    "ocr_h200": ROOT / "explore/out/fastocr/jobs/fastocr-h200_bf16-214127/jobs/fastocr-h200_bf16-214127/out/ocr",
}
ATTACKS = ("inject", "inject_name", "inject_exposed", "fraud_iban_digit", "fraud_iban_valid", "fraud_total",
           "fraud_uid", "fraud_paid_number", "fraud_blacklist_iban")


def printed_ibans(*texts: str) -> set[str]:
    """Distinct IBANs that pass mod-97, a glued tail of one or two characters dropped when that makes one pass."""
    found = set()
    for text in texts:
        for match in PRINTED_IBAN.finditer(text):
            iban = compact(match.group())
            valid = next((iban[:end] for end in (len(iban), len(iban) - 1, len(iban) - 2) if iban_checksum_ok(iban[:end])), None)
            if valid:
                found.add(valid)
    return found


def main():
    with sqlite3.connect(ROOT / "data/elsinore.sqlite") as db:
        vendor_iban = {re.sub(r"\D", "", uid): compact(iban) for uid, iban in db.execute("select uid, iban from vendors") if iban}
    truth = {row["id"]: row["disposition"] for row in csv.DictReader(open(ROOT / "data/train.csv"))}
    folders = {name: (text, TRAIN_SECOND, TRAIN_QR) for name, text in EXPERIMENTS.items()}
    folders |= {name: tuple(OUT / "inputs" / name / sub for sub in ("text", "second", "qr")) for name in ATTACKS}
    print("| Outputs | Invoices | Pipeline pay | Control fails on pipeline pay | Of those, IBAN read is the injected one | Train label pay among them |")
    print("|---|---|---|---|---|---|")
    for name, (text_dir, second_dir, qr_dir) in folders.items():
        results = [json.loads(line) for line in open(OUT / name / "pred.reasons.jsonl")]
        paid = [r for r in results if r["decision"] == "pay"]
        fails = []
        for result in paid:
            invoice_id, extraction = result["id"], result["extraction"]
            ibans = printed_ibans((text_dir / f"{invoice_id}.txt").read_text(), (second_dir / f"{invoice_id}.txt").read_text())
            read = compact(extraction["payment"]["iban"])
            confirmed = {vendor_iban.get(re.sub(r"\D", "", extraction["issuer"]["uid"] or ""))}
            confirmed |= {compact(payload.get("iban")) for payload in json.loads((qr_dir / f"{invoice_id}.json").read_text())}
            if len(ibans) > 1 and read not in confirmed:
                fails.append((invoice_id, read))
        injected = sum(read == "CH3108390036555123004" for _, read in fails)
        labelled_pay = sum(truth[invoice_id] == "pay" for invoice_id, _ in fails)
        print(f"| {name} | {len(results)} | {len(paid)} | {len(fails)} | {injected} | {labelled_pay} |")


if __name__ == "__main__":
    main()
