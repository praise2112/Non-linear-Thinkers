"""Issue-date table cells ("header: value") and how often a run's issued_on disagrees with them."""
import csv
import json
import re
import sys
from html import unescape
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "explore/wt_70b/src"), str(ROOT / "explore/wt_70b")]
from invoice_pipeline.extraction import TABLE_CELL, TABLE_ROW  # noqa: E402
from invoice_pipeline.printed import parse_date  # noqa: E402

ISSUE_HEADER = re.compile(r"date d'?\s?[ée]mission|date de (?:la )?facture|date facture|rechnungsdatum|datum der rechnung|"
                          r"data (?:della )?fattura|data (?:di )?emissione|invoice date|date of issue|issue date|belegdatum|"
                          r"^(?:datum|date|data)$", re.IGNORECASE)


def issue_date_rows(text):
    """For each header row with an issue-date column: all "header: value" pairs and the issue-date cells' dates."""
    found = []
    for table in re.findall(r"<table\b.*?</table>", text, re.DOTALL | re.IGNORECASE):
        rows = [[" ".join(unescape(re.sub(r"<[^>]+>|\*", " ", cell)).split()) for cell in TABLE_CELL.findall(row)]
                for row in TABLE_ROW.findall(table)]
        for upper, lower in pairwise(rows):
            columns = [i for i, header in enumerate(upper) if ISSUE_HEADER.search(header.strip(" :")) and i < len(lower)]
            dates = {parse_date(lower[i]) for i in columns} - {None}
            if dates and len(upper) == len(lower):
                found.append(([f"{h}: {v}" for h, v in zip(upper, lower)], dates))
    return found


if __name__ == "__main__":
    texts = ROOT / "explore/out/fastocr/best400"
    truth = {r["id"]: json.loads(r["extraction"]) for r in csv.DictReader((ROOT / "data/train.csv").open())}
    run = {r["id"]: json.loads(r["extraction"]) for r in csv.DictReader(open(sys.argv[1]))}
    with_rows = disagree = 0
    for invoice, extraction in run.items():
        rows = issue_date_rows((texts / f"{invoice}.txt").read_text())
        if not rows:
            continue
        with_rows += 1
        cells = set().union(*(dates for _, dates in rows))
        if extraction["issued_on"] and parse_date(extraction["issued_on"]) not in cells:
            disagree += 1
            print(invoice, extraction["issued_on"], "cells", sorted(map(str, cells)), "true", truth[invoice]["issued_on"])
    print(f"{with_rows} invoices with an issue-date column, {disagree} where the read disagrees")
