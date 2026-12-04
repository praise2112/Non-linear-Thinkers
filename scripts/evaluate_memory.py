"""Run a paired baseline/Memory validation on identical cached OCR inputs.

This script requires --allow-model-calls because the invoice pipeline may contact the
configured Apertus gateway. It never submits to the competition platform.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


REQUIRED_MODULES = ("dateparser", "dotenv", "httpx", "openai", "pandas", "pydantic")


def _write_status(path: Path, result: dict[str, Any]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["status"] == "complete" else 2


def _ids(path: Path) -> list[str]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or "id" not in reader.fieldnames:
            raise ValueError("ID file must be a CSV with an id column.")
        values = [row["id"] for row in reader]
    if not values or any(not value for value in values) or len(values) != len(set(values)):
        raise ValueError("ID list must be non-empty, unique, and contain no blank IDs.")
    return values


def _ground_truth_ids(path: Path) -> set[str]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or "id" not in reader.fieldnames:
            raise ValueError("Ground-truth CSV must contain an id column.")
        return {row["id"] for row in reader}


def _input_hashes(ids: list[str], *directories: Path | None) -> dict[str, dict[str, str]]:
    hashes: dict[str, dict[str, str]] = {}
    for directory in directories:
        if directory is None:
            continue
        for invoice_id in ids:
            path = directory / f"{invoice_id}.txt"
            if not path.is_file():
                raise FileNotFoundError(f"OCR input missing for selected invoice: {invoice_id}")
            hashes.setdefault(invoice_id, {})[str(directory.resolve())] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    return hashes


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, child in value.items():
            result.update(_flatten(child, f"{prefix}.{key}" if prefix else str(key)))
        return result
    if isinstance(value, list):
        return {prefix: value}
    return {prefix: value}


def _read_submission(path: Path) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["id", "extraction", "decision"]:
            raise ValueError(f"Unexpected submission columns in {path.name}.")
        result = {row["id"]: row for row in reader}
    return result


def _compare(baseline_path: Path, memory_path: Path) -> dict[str, Any]:
    baseline = _read_submission(baseline_path)
    memory = _read_submission(memory_path)
    if set(baseline) != set(memory):
        raise ValueError("Paired outputs contain different invoice IDs.")
    changed_fields: dict[str, list[str]] = {}
    decision_changes = []
    for invoice_id in sorted(baseline):
        left = json.loads(baseline[invoice_id]["extraction"])
        right = json.loads(memory[invoice_id]["extraction"])
        left_flat, right_flat = _flatten(left), _flatten(right)
        paths = sorted(
            key for key in set(left_flat) | set(right_flat)
            if left_flat.get(key) != right_flat.get(key)
        )
        if paths:
            changed_fields[invoice_id] = paths
        if baseline[invoice_id]["decision"] != memory[invoice_id]["decision"]:
            decision_changes.append({
                "id": invoice_id,
                "baseline": baseline[invoice_id]["decision"],
                "memory": memory[invoice_id]["decision"],
            })
    return {
        "invoice_count": len(baseline),
        "field_differences": changed_fields,
        "decision_changes": decision_changes,
    }


def _run(command: list[str], cwd: Path, log_path: Path) -> tuple[int, float]:
    started = time.perf_counter()
    completed = subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)
    elapsed = time.perf_counter() - started
    log_path.write_text(
        "STDOUT\n" + completed.stdout + "\nSTDERR\n" + completed.stderr,
        encoding="utf-8",
    )
    return completed.returncode, elapsed


def _memory_timings(reasons_path: Path) -> dict[str, Any]:
    records = [
        json.loads(line)
        for line in reasons_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    durations = [float(row["memory_seconds"]) for row in records if "memory_seconds" in row]
    unavailable = sum(row.get("memory_status") == "unavailable" for row in records)
    return {
        "invoice_timings_recorded": len(durations),
        "lookup_total_seconds": sum(durations),
        "lookup_mean_seconds": sum(durations) / len(durations) if durations else None,
        "unavailable_lookups": unavailable,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ids", type=Path, required=True, help="CSV with an id column.")
    parser.add_argument("--text-dir", type=Path, required=True, help="Cached primary OCR text.")
    parser.add_argument("--second-text-dir", type=Path, help="Cached second OCR text.")
    parser.add_argument("--records", type=Path, default=Path("data/elsinore.sqlite"))
    parser.add_argument("--ground-truths", type=Path, default=Path("data/train.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("output/memory-eval"))
    parser.add_argument(
        "--allow-model-calls",
        action="store_true",
        help="Explicitly authorize calls to the configured Apertus gateway.",
    )
    args = parser.parse_args()
    root = Path.cwd()
    out_dir = args.out_dir.resolve()
    status_file = out_dir / "evaluation_status.json"
    missing = [name for name in REQUIRED_MODULES if importlib.util.find_spec(name) is None]
    if missing:
        return _write_status(status_file, {
            "status": "not_executable",
            "reason": "Required runtime dependencies are missing.",
            "missing_dependencies": missing,
        })
    if not args.allow_model_calls:
        return _write_status(status_file, {
            "status": "not_executable",
            "reason": "Model calls are disabled. Re-run with --allow-model-calls only after authorization.",
        })

    try:
        invoice_ids = _ids(args.ids)
        hashes = _input_hashes(invoice_ids, args.text_dir, args.second_text_dir)
        absent_ids = sorted(set(invoice_ids) - _ground_truth_ids(args.ground_truths))
        if absent_ids:
            raise ValueError("Selected IDs are not all present in the ground-truth CSV.")
    except (OSError, ValueError) as error:
        return _write_status(status_file, {
            "status": "not_executable",
            "reason": str(error),
        })
    if not args.records.is_file() or not args.ground_truths.is_file():
        return _write_status(status_file, {
            "status": "not_executable",
            "reason": "Records database or official ground-truth CSV is unavailable.",
        })

    common = [
        "--text-dir", str(args.text_dir.resolve()),
        "--ids", str(args.ids.resolve()),
        "--records", str(args.records.resolve()),
    ]
    if args.second_text_dir:
        common += ["--second-text-dir", str(args.second_text_dir.resolve())]

    run_results = {}
    for label, enabled in (("baseline", False), ("memory", True)):
        run_dir = out_dir / label
        run_dir.mkdir(parents=True, exist_ok=True)
        submission = run_dir / "submission.csv"
        command = [
            sys.executable, "-m", "invoice_pipeline", *common,
            "--cache-dir", str((run_dir / "cache").resolve()),
            "--out", str(submission),
        ]
        if enabled:
            command.append("--memory")
        code, seconds = _run(command, root, run_dir / "pipeline.log")
        run_results[label] = {"exit_code": code, "wall_seconds": seconds, "submission": str(submission)}
        if code != 0 or not submission.is_file():
            return _write_status(status_file, {
                "status": "failed",
                "reason": f"{label} pipeline run did not produce a valid submission.",
                "runs": run_results,
                "ocr_input_sha256": hashes,
            })

    comparison = _compare(
        Path(run_results["baseline"]["submission"]),
        Path(run_results["memory"]["submission"]),
    )
    scoring = {}
    for label in ("baseline", "memory"):
        run_dir = out_dir / label
        code, seconds = _run(
            [sys.executable, "-m", "utils.score", run_results[label]["submission"],
             str(args.ground_truths.resolve()), "--only-submitted"],
            root,
            run_dir / "scorer.log",
        )
        scoring[label] = {"exit_code": code, "wall_seconds": seconds}
    memory_timings = _memory_timings(
        Path(run_results["memory"]["submission"]).with_suffix(".reasons.jsonl")
    )
    summary = {
        "status": "complete" if all(row["exit_code"] == 0 for row in scoring.values()) else "failed",
        "same_invoice_ids": True,
        "same_ocr_inputs": True,
        "same_process_and_dotenv_model_configuration": True,
        "separate_model_caches": True,
        "official_scorer": "python -m utils.score --only-submitted",
        "runs": run_results,
        "scoring": scoring,
        "comparison": comparison,
        "latency_overhead_seconds": run_results["memory"]["wall_seconds"] - run_results["baseline"]["wall_seconds"],
        "memory_lookup_latency": memory_timings,
        "ocr_input_sha256": hashes,
        "note": "Per-run logs are local artifacts; no competition submission is performed.",
    }
    return _write_status(status_file, summary)


if __name__ == "__main__":
    raise SystemExit(main())
