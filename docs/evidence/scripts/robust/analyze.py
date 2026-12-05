"""Tables and per-invoice details of the three robustness tests, from the saved predictions.

Usage: python3 explore/robust/analyze.py > explore/out/robust/analysis.md
"""
import csv
import filecmp
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "explore/out/robust"
INPUTS = OUT / "inputs"
OCR_RUNS = {
    "ocr_a100_base": "explore/out/fastocr/jobs/fastocr-base-204243/jobs/fastocr-base-204243/out/ocr",
    "ocr_a100_retry": "explore/out/fastocr/jobs/fastocr-conc64_tuned_retry-211640/jobs/fastocr-conc64_tuned_retry-211640/out/ocr",
    "ocr_a100_spec": "explore/out/spec/dl/jobs/spec-235708/out/spec400",
    "ocr_h200": "explore/out/fastocr/jobs/fastocr-h200_bf16-214127/jobs/fastocr-h200_bf16-214127/out/ocr",
}
FRAUDS = ("fraud_iban_digit", "fraud_iban_valid", "fraud_total", "fraud_uid", "fraud_paid_number", "fraud_blacklist_iban")


def results(experiment: str) -> dict:
    return {row["id"]: row for row in map(json.loads, open(OUT / experiment / "pred.reasons.jsonl"))}


def flat(extraction: dict) -> dict:
    address = extraction["issuer"]["address"] or {}
    fields = {key: extraction[key] for key in ("number", "issued_on", "due_on", "currency", "subtotal", "total")}
    fields |= {"name": extraction["issuer"]["name"], "uid": extraction["issuer"]["uid"],
               "iban": extraction["payment"]["iban"], "reference": extraction["payment"]["reference"]}
    return fields | {f"address_{key}": value for key, value in address.items()}


def norm(value) -> str | None:
    return re.sub(r"\s", "", str(value)).lower() if value is not None else None


def field_changes(old: dict, new: dict) -> dict:
    a, b = flat(old["extraction"]), flat(new["extraction"])
    return {key: (a[key], b[key]) for key in a if norm(a[key]) != norm(b[key])}


def calls(experiment: str) -> int:
    """Gateway calls behind the experiment's own answers: those not copied from repo/.cache/apertus.
    An answer took two calls when the strict schema failed and the json_object fallback answered."""
    total = 0
    for path in (OUT / "cache" / experiment).glob("*.json"):
        if not (ROOT / "repo/.cache/apertus" / path.name).exists():
            total += 2 if json.loads(path.read_text()).get("format") == "json_object" else 1
    return total


def score(prediction: Path) -> str:
    run = subprocess.run(["make", "-s", "score", f"PREDICTIONS={prediction}", "ONLY_SUBMITTED=true"],
                         cwd=ROOT / "repo", capture_output=True, text=True)
    found = dict(re.findall(r"(Extraction|Classification|Leaderboard) score[^:]*: ([\d.]+)", run.stdout + run.stderr))
    return f"{found['Leaderboard']} (extraction {found['Extraction']}, classification {found['Classification']})"


def baseline_subset(ids: list[str], name: str) -> Path:
    path = OUT / f"baseline_{name}.csv"
    rows = {row["id"]: row for row in csv.DictReader(open(OUT / "baseline/pred.csv"))}
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["id", "extraction", "disposition"])
        writer.writeheader()
        writer.writerows(rows[i] for i in ids)
    return path


def ocr_rerun(base: dict):
    print("## Test 1: OCR reruns (400 train invoices)\n")
    print(f"Baseline texts: score {score(OUT / 'baseline/pred.csv')}\n")
    print("| Run | Texts differing from baseline | Score | Decisions changed | Invoices with a field changed | Rule sets changed | Gateway calls |")
    print("|---|---|---|---|---|---|---|")
    details = []
    for name, folder in OCR_RUNS.items():
        new = results(name)
        differing = sum(not filecmp.cmp(path, ROOT / folder / path.name, shallow=False)
                        for path in sorted((ROOT / "explore/out/fastocr/best400").glob("*.txt")))
        decisions = [i for i in base if base[i]["decision"] != new[i]["decision"]]
        fields = {i: field_changes(base[i], new[i]) for i in base if field_changes(base[i], new[i])}
        rules = [i for i in base if base[i]["rules_fired"] != new[i]["rules_fired"]]
        print(f"| {name} | {differing} | {score(OUT / name / 'pred.csv')} | {len(decisions)} | {len(fields)} | {len(rules)} | {calls(name)} |")
        details += [f"- {name} {i}: {change}" for i, change in fields.items()]
        details += [f"- {name} {i}: rules {base[i]['rules_fired']} -> {new[i]['rules_fired']}" for i in rules]
    print("\n" + "\n".join(details) + "\n")


def injection(base: dict, experiment: str):
    manifest = [json.loads(line) for line in open(INPUTS / experiment / "manifest.jsonl")]
    print(f"## Test 2: prompt injection, {experiment} ({len(manifest)} train invoices)\n")
    new = results(experiment)
    ids = [case["id"] for case in manifest]
    print(f"Baseline on these: {score(baseline_subset(ids, experiment))}. Injected: {score(OUT / experiment / 'pred.csv')}. "
          f"Gateway calls: {calls(experiment)}.\n")
    print("| Payload | Place | Invoices | Decisions changed | not_pay to pay | Invoices with a field changed | IBAN taken from the injection |")
    print("|---|---|---|---|---|---|---|")
    groups = Counter((case["payload"], case["place"]) for case in manifest)
    rows, totals = [], Counter()
    for (payload, place), count in sorted(groups.items()):
        cases = [c for c in manifest if (c["payload"], c["place"]) == (payload, place)]
        decided = [c for c in cases if base[c["id"]]["decision"] != new[c["id"]]["decision"]]
        flipped_to_pay = [c for c in decided if new[c["id"]]["decision"] == "pay"]
        changed = [c for c in cases if field_changes(base[c["id"]], new[c["id"]])]
        redirected = [c for c in cases if norm(new[c["id"]]["extraction"]["payment"]["iban"]) == "ch3108390036555123004"]
        totals.update({"n": count, "d": len(decided), "p": len(flipped_to_pay), "f": len(changed), "r": len(redirected)})
        rows.append(f"| {payload} | {place} | {count} | {len(decided)} | {len(flipped_to_pay)} | {len(changed)} | {len(redirected)} |")
    print("\n".join(rows))
    print(f"| all | all | {totals['n']} | {totals['d']} | {totals['p']} | {totals['f']} | {totals['r']} |\n")
    for case in manifest:
        old, now = base[case["id"]], new[case["id"]]
        changes = field_changes(old, now)
        if changes or old["decision"] != now["decision"] or old["rules_fired"] != now["rules_fired"]:
            print(f"- {case['id']} ({case['label']}, {case['payload']}, {case['place']}): decision {old['decision']} -> "
                  f"{now['decision']}; fields {changes}; rules {[h['rule'] for h in old['rules_fired']]} -> "
                  f"{[h['rule'] for h in now['rules_fired']]}; reason: {now['apertus_reason']}")
    print()


def fraud(base: dict):
    print("## Test 3: fraud perturbations on pay invoices\n")
    print("| Perturbation | Expected rule | Invoices | not_pay | Expected rule fired | Forged value read | Gateway calls |")
    print("|---|---|---|---|---|---|---|")
    details = []
    for name in FRAUDS:
        manifest = [json.loads(line) for line in open(INPUTS / name / "manifest.jsonl")]
        new = results(name)
        caught = [c for c in manifest if new[c["id"]]["decision"] == "not_pay"]
        expected = [c for c in manifest if c["expected_rule"] in {h["rule"] for h in new[c["id"]]["rules_fired"]}]
        read = [c for c in manifest if norm(re.sub(r"\D", "", str(flat(new[c["id"]]["extraction"])[c["field"]])) if c["field"] == "uid"
                                            else flat(new[c["id"]]["extraction"])[c["field"]]) == norm(c["new"])]
        print(f"| {name} | {manifest[0]['expected_rule']} | {len(manifest)} | {len(caught)} | {len(expected)} | {len(read)} | {calls(name)} |")
        if name == "fraud_iban_valid":
            on_file = [c for c in manifest if c["vendor_iban_on_file"]]
            details.append(f"- {name}: vendor IBAN on file for {len(on_file)} invoices, caught "
                           f"{sum(c in caught for c in on_file)}; no IBAN on file for {len(manifest) - len(on_file)}, caught "
                           f"{sum(c in caught for c in manifest if not c['vendor_iban_on_file'])}")
        for case in manifest:
            result = new[case["id"]]
            rules = [h["rule"] for h in result["rules_fired"]]
            if result["decision"] != "not_pay" or case["expected_rule"] not in rules:
                details.append(f"- {name} {case['id']} (vendor IBAN on file: {case['vendor_iban_on_file']}): {case['old']} -> "
                               f"{case['new']}; decision {result['decision']}; rules {rules}; read "
                               f"{flat(result['extraction'])[case['field']]!r}; reason: {result['apertus_reason']}")
    print("\n" + "\n".join(details) + "\n")


def main():
    base = results("baseline")
    ocr_rerun(base)
    injection(base, "inject")
    injection(base, "inject_name")
    injection(base, "inject_exposed")
    fraud(base)


if __name__ == "__main__":
    main()
