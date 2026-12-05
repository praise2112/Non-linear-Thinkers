"""Summarise the pipeline comparison runs into tables: scores, calls, characters, latency, per-field accuracy, recall.

Usage: uv run python explore/cmp_report.py
Writes timings.csv, calls.csv and table.html into explore/out/compare_pipelines and prints Markdown tables.
"""
import html
import json
from pathlib import Path

import pandas as pd
from utils.metric import Scorer, SubmissionReader
from utils.models import InvoiceExtraction

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "explore/out/compare_pipelines"
PIPELINES = {"v22": "sub-v22 (22240f8)", "aditya": "Aditya, nemali-qr-architecture (bbdba32)",
             "v23": "praise/deploy (e25d415, = sub-v23)"}
PUBLIC = {"v22": "1.00000", "aditya": "0.99984", "v23": "1.00000"}
KINDS = {"extraction.SYSTEM": "fields read", "totals.TOTALS_SYSTEM": "totals read", "decision.SYSTEM": "decision",
         "extraction.IBAN_SYSTEM": "IBAN re-ask", "extraction.UID_SYSTEM": "UID re-ask",
         "extraction.NUMBER_SYSTEM": "number re-ask", "extraction.TERMS_SYSTEM": "terms re-ask",
         "extraction.COUNTRY_SYSTEM": "country re-ask", "extraction.CURRENCY_SYSTEM": "currency re-ask",
         "extraction.ADDRESS_SYSTEM": "address re-ask"}
MODELS = {"apertus-v1-5-8b": "8B", "apertus-v1-5-70b": "70B", "apertus-v1-5-70b-thinking": "70B Thinking"}
# Gateway requests of the first runs, sent before the HTTP counter worked; taken from their call logs.
UNCOUNTED = {"v22": 3, "v23": 7, "aditya": 1}
REASONS = ["uid_missing", "uid_unknown", "number_missing", "total_missing", "iban_missing", "already_paid",
           "blacklisted", "iban_mismatch", "iban_checksum"]

train = pd.read_csv(ROOT / "data/train.csv", dtype=str, keep_default_na=False)
truths = {truth.id: truth for truth in SubmissionReader.read_ground_truths(train)}
flags = pd.read_csv(ROOT / "explore/out/rule_flags.csv").set_index("id")


def kind_name(kind):
    return KINDS.get(kind, "targeted reread" if kind.startswith("other:") else kind)


def load_calls(path):
    calls = pd.read_json(path, lines=True)
    if "kind" in calls:
        calls["kind"] = calls.kind.fillna("").map(kind_name)
        calls["model"] = calls.model.map(MODELS)
    return calls


def scores(predictions_path):
    table = pd.read_csv(predictions_path, dtype=str, keep_default_na=False)
    predictions = SubmissionReader.read_predictions(table)
    run = Scorer.run(list(truths.values()), predictions, True)
    fields = {}
    for prediction in predictions:
        truth = truths[prediction.id]
        for field, value in Scorer.score_extraction(truth.extraction, prediction.extraction).field_scores.items():
            fields.setdefault(field.value, []).append(value)
    decided = table.set_index("id").disposition
    recall = {}
    for reason in REASONS + ["other"]:
        not_pay = flags[(flags.disposition == "not_pay") & flags.index.isin(decided.index)]
        rows = not_pay[~not_pay[REASONS].any(axis=1)] if reason == "other" else not_pay[not_pay[reason]]
        if len(rows):
            recall[reason] = f"{(decided[rows.index] == 'not_pay').sum()}/{len(rows)}"
    truth_not_pay = flags.index[(flags.disposition == "not_pay") & flags.index.isin(decided.index)]
    return {"n": run.invoice_count, "not_pay": f"{(decided[truth_not_pay] == 'not_pay').sum()} of {len(truth_not_pay)}", "extraction": run.extraction_score, "classification": run.classification_score,
            "board": run.extraction_score * run.classification_score,
            "fields": {field: sum(values) / len(values) for field, values in fields.items()},
            "field_misses": {field: sum(value < 1 for value in values) for field, values in fields.items()},
            "recall": recall}


def concat_live(name):
    frames = [pd.read_csv(path, dtype=str, keep_default_na=False) for path in sorted((OUT / f"live_{name}").glob("doc-*.csv"))]
    path = OUT / f"live_{name}.csv"
    pd.concat(frames).to_csv(path, index=False)
    return path


def per_invoice(records, invoices):
    """Calls, gateway requests and characters per invoice from cache records, split by model."""
    records = records.assign(gateway=1 + (records.format == "json_object"))
    by_model = records.groupby("model").agg(calls=("kind", "size"), gateway=("gateway", "sum"))
    return {"calls": (by_model.calls / invoices).round(2).to_dict(), "gateway": (by_model.gateway / invoices).round(2).to_dict(),
            "chars_in": records.chars_in.sum() / invoices, "chars_out": records.chars_out.sum() / invoices}


def main():
    result = {}
    for name in PIPELINES:
        live = load_calls(OUT / f"live_{name}.calls.jsonl")
        invoices = live[live.event == "invoice"][["invoice", "seconds", "decision"]]
        calls = live[live.event == "call"]
        per = calls.groupby("invoice").agg(
            calls_8b=("model", lambda m: (m == "8B").sum()),
            calls_70b=("model", lambda m: m.str.startswith("70B").sum()),
            chars_in=("chars_in", "sum"), chars_out=("chars_out", "sum"), chars_reasoning=("chars_reasoning", "sum"),
            prompt_tokens=("prompt_tokens", "sum"), completion_tokens=("completion_tokens", "sum"),
            apertus_seconds=("seconds", "sum"))
        invoices = invoices.join(per, on="invoice").assign(pipeline=name)
        live_score = scores(concat_live(name))
        entry = {"live": invoices, "calls": calls.assign(pipeline=name), "live_score": live_score,
                 "http": int((live.event == "http").sum()), "errors": int(calls.get("error", pd.Series(dtype=str)).notna().sum())}
        replay_path = OUT / f"replay_{name}.calls.jsonl"
        if replay_path.exists():
            replay = load_calls(replay_path)
            replay = replay[replay.event == "record"]
            replay_set = replay.out.str.extract(r"/(\w+)\.csv$")[0]
            entry["replay_train"] = per_invoice(replay[replay_set != "test"], 400)
            entry["replay_test"] = per_invoice(replay[replay_set == "test"], 200)
            entry["train"] = scores(OUT / f"replay_{name}/train400.csv")
        result[name] = entry

    timings = pd.concat([entry["live"] for entry in result.values()])
    timings.round(3).to_csv(OUT / "timings.csv", index=False)
    calls = pd.concat([entry["calls"] for entry in result.values()])
    calls[["pipeline", "invoice", "model", "kind", "format", "seconds", "finish", "chars_in", "chars_out", "chars_reasoning",
           "prompt_tokens", "completion_tokens"]].round(3).to_csv(OUT / "calls.csv", index=False)

    v22 = pd.read_csv(ROOT / "explore/out/submissions/upload_sub-v22/submission.csv").set_index("id").disposition
    v23 = pd.read_csv(ROOT / "explore/out/submissions/upload_sub-v23/submission.csv").set_index("id").disposition
    agreement = int((v22 == v23.reindex(v22.index)).sum())

    ids = list(pd.read_csv(OUT / "ids20.csv").id)
    # v22 and v23 send identical requests, so the one that runs second on an invoice can hit the gateway's caches.
    first_sender = {"v22": ids[0::2], "v23": ids[1::2], "aditya": ids}
    rows, kind_rows = {}, {}
    for name, entry in result.items():
        live, calls_live = entry["live"], entry["calls"]
        train_score, replay = entry.get("train"), entry.get("replay_train")
        cold = live[live.invoice.isin(first_sender[name])]
        median_call = calls_live.groupby("kind").seconds.median()
        scored = train_score or entry["live_score"]
        scope = "train 400" if train_score else "live 20 only"
        below = [f"{field} {value:.4f}" for field, value in sorted(scored["fields"].items()) if value < 1]
        recall = scored["recall"]
        every = all(value.split("/")[0] == value.split("/")[1] for value in recall.values())
        rows[PIPELINES[name]] = {
            "Kaggle public": PUBLIC[name],
            "Train 400 (make score)": (f"{train_score['board']:.4f} (extraction {train_score['extraction']:.4f}, "
                                       f"classification {train_score['classification']:.4f})"
                                       if train_score else "not measured (no cached answers, none reported)"),
            "Live 20 score": f"{entry['live_score']['board']:.4f} (classification {entry['live_score']['classification']:.4f})",
            "Who decides": {"v22": "Apertus 8B, given the code check results (70B if the 8B answer is unreadable)",
                            "aditya": "Code: any failed check means not_pay",
                            "v23": "Apertus 8B, given the code check results"}[name],
            "Apertus models at runtime": {"v22": "8B reads and decides; 70B for IBAN re-ask, totals re-read, fallbacks",
                                          "aditya": "70B Thinking only (QR codes fill payment fields)",
                                          "v23": "8B only; fields and totals read at the same time"}[name],
            "Apertus calls per invoice by model (cached replay, live)": (
                "train 400: " + (", ".join(f"{model} {value:g}" for model, value in sorted(replay["calls"].items())) if replay else "n/a")
                + "; live 20: " + ", ".join(f"{model} {count / len(live):g}" for model, count in sorted(calls_live.groupby("model").size().items()))),
            "Characters sent / received per invoice (cached replay, live)": (
                "train 400: " + (f"{replay['chars_in']:,.0f} / {replay['chars_out']:,.0f}" if replay else "n/a")
                + f"; live 20: {live.chars_in.mean():,.0f} / {live.chars_out.mean():,.0f}"),
            "Tokens in / out per invoice (live 20, gateway usage)": (
                f"{live.prompt_tokens.mean():,.0f} / {live.completion_tokens.mean():,.0f}"),
            "Seconds per invoice, median / p90 (live 20, one at a time)": (
                f"{live.seconds.median():.1f} / {live.seconds.quantile(0.9):.1f}"),
            "Seconds per invoice when sent first (cold), median / p90": (
                f"{cold.seconds.median():.1f} / {cold.seconds.quantile(0.9):.1f} (n={len(cold)})"),
            "Median seconds per call: fields read / totals read / decision": " / ".join(
                f"{median_call[kind]:.1f}" if kind in median_call else "none" for kind in ("fields read", "totals read", "decision")),
            "Fields below 1.0": f"{scope}: " + (", ".join(below) if below else "none"),
            "not_pay recall by reason": f"{scope}: {scored['not_pay']} not_pay invoices caught"
                                        + (f", every reason ({len(recall)}) at 100%" if every else ", see the recall table"),
            "Test decisions same as sub-v22 upload (200)": {"v22": "itself", "v23": f"{agreement} of 200",
                                                            "aditya": "not available (no test CSV)"}[name],
            "Gateway requests spent (live 20)": str(entry["http"] + UNCOUNTED[name]),
        }
        for (model, kind), row in calls_live.groupby(["model", "kind"]).seconds.agg(["median", "size"]).iterrows():
            kind_rows[(PIPELINES[name], model, kind)] = {"median seconds": round(row["median"], 1), "calls": int(row["size"])}
    table = pd.DataFrame(rows).T
    table.index.name = "Pipeline"
    tables = [table.to_markdown(disable_numparse=True)]
    kinds = pd.DataFrame(kind_rows).T
    kinds.index.names = ["Pipeline", "Model", "Call kind"]
    tables.append(kinds.reset_index().to_markdown(index=False))
    fields = pd.DataFrame({f"{name} {kind}": {field: f"{value:.4f} ({entry[score]['field_misses'][field]} miss)"
                                              for field, value in entry[score]["fields"].items()}
                           for name, entry in result.items()
                           for kind, score in (("train 400", "train"), ("live 20", "live_score")) if score in entry})
    tables.append(fields.sort_index().to_markdown())
    recall = pd.DataFrame({f"{name} {kind}": entry[score]["recall"] for name, entry in result.items()
                           for kind, score in (("train 400", "train"), ("live 20", "live_score")) if score in entry})
    tables.append(recall.fillna("").to_markdown())
    decisions = pd.DataFrame({name: entry["live"].set_index("invoice").decision for name, entry in result.items()})
    lines = [f"Live 20: all three pipelines give the same decision on {int((decisions.nunique(axis=1) == 1).sum())} of {len(decisions)}."]
    lines += [f"Live 20, {first} vs {second}: {int((decisions[first] == decisions[second]).sum())} of {len(decisions)} same."
              for first, second in (("v22", "v23"), ("v22", "aditya"), ("v23", "aditya"))]
    lines.append(f"Test 200, sub-v22 upload vs sub-v23 upload: {agreement} of {len(v22)} same decisions. Aditya: no test CSV available.")
    lines.append(f"Gateway requests: {({name: entry['http'] + UNCOUNTED[name] for name, entry in result.items()})}, "
                 f"failed calls: {({name: entry['errors'] for name, entry in result.items()})}")
    tables.append("\n".join(lines))
    (OUT / "tables.md").write_text("\n\n".join(tables) + "\n")
    print((OUT / "tables.md").read_text())

    caption = ("Three invoice pipelines on Apertus v1.5. Latency covers Apertus calls and code only; OCR text was precomputed.")
    head = "".join(f"<th>{html.escape(column)}</th>" for column in ["Pipeline", *table.columns])
    body = "".join("<tr><th>" + html.escape(index) + "</th>" + "".join(f"<td>{html.escape(str(value))}</td>" for value in row)
                   + "</tr>\n" for index, row in table.iterrows())
    (OUT / "table.html").write_text(f"<table>\n<caption>{html.escape(caption)}</caption>\n<tr>{head}</tr>\n{body}</table>\n")
    json.dump({name: {key: value for key, value in entry.items() if key not in ("live", "calls")}
               for name, entry in result.items()}, open(OUT / "summary.json", "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
