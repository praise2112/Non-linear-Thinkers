"""Run the praise/iban-check pipeline (explore/wt_iban) on one input set from a fresh copy of a saved Apertus cache.

Usage: explore/wt_iban/.venv/bin/python explore/iban_check/run.py <name> --cache-src D --text-dir D --second-text-dir D
       --qr-dir D --ids CSV [--allow-unconfirmed-decisions] [--score]
A cache miss fails its invoice, except, with --allow-unconfirmed-decisions, a decision call whose controls list
iban_unconfirmed: that one goes to the gateway and is counted. Outputs go to explore/out/iban_check/<name>/.
"""
import argparse
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
PIPELINE = ROOT / "explore/wt_iban"
sys.path[:0] = [str(PIPELINE / "src"), str(PIPELINE)]

from invoice_pipeline import __main__ as main_module  # noqa: E402
from invoice_pipeline import llm  # noqa: E402

assert str(PIPELINE) in main_module.__file__, main_module.__file__

parser = argparse.ArgumentParser()
parser.add_argument("name")
parser.add_argument("--cache-src", type=Path, required=True)
parser.add_argument("--text-dir", type=Path, required=True)
parser.add_argument("--second-text-dir", type=Path, required=True)
parser.add_argument("--qr-dir", type=Path, required=True)
parser.add_argument("--ids", type=Path, required=True)
parser.add_argument("--allow-unconfirmed-decisions", action="store_true")
parser.add_argument("--score", action="store_true")
args = parser.parse_args()
for name in ("cache_src", "text_dir", "second_text_dir", "qr_dir", "ids"):
    setattr(args, name, getattr(args, name).absolute())

out_dir = ROOT / "explore/out/iban_check" / args.name
cache_dir = ROOT / "explore/out/iban_check/cache" / args.name
out_dir.mkdir(parents=True, exist_ok=True)
if not cache_dir.exists():
    shutil.copytree(args.cache_src, cache_dir)
os.environ.update({name: value for name, value in dotenv_values(ROOT / ".env").items() if value})
assert os.environ["LLM_NAME"] == "apertus-v1-5-8b", os.environ["LLM_NAME"]

lock = threading.Lock()
counts = {"gateway_requests": 0, "refused_misses": 0}
original_cached_answer = llm.ApertusClient.cached_answer


def guarded_cached_answer(self, messages, schema, max_tokens):
    request = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    key = llm.hashlib.sha256(llm.json.dumps([request, schema], sort_keys=True).encode()).hexdigest()
    if not (self.cache_dir / f"{key}.json").exists():
        allowed = args.allow_unconfirmed_decisions and "FAILED iban_unconfirmed" in messages[-1]["content"]
        with lock:
            counts["gateway_requests" if allowed else "refused_misses"] += 1
        if not allowed:
            raise OSError("cache miss outside an iban_unconfirmed decision")
    return original_cached_answer(self, messages, schema, max_tokens)


llm.ApertusClient.cached_answer = guarded_cached_answer
os.chdir(PIPELINE)
prediction = out_dir / "pred.csv"
sys.argv = ["invoice_pipeline", "--text-dir", str(args.text_dir),
            "--second-text-dir", str(args.second_text_dir), "--qr-dir", str(args.qr_dir), "--ids", str(args.ids), "--out", str(prediction), "--cache-dir", str(cache_dir), "--workers", "8"]
try:
    main_module.main()
except SystemExit as stop:
    print("pipeline exit:", stop)
print("calls:", counts, flush=True)
if args.score:
    score = subprocess.run(["make", "-s", "score", f"PREDICTIONS={prediction}", "ONLY_SUBMITTED=true"],
                           cwd=ROOT / "repo", capture_output=True, text=True)
    lines = [line.split("| ")[-1] for line in (score.stdout + score.stderr).splitlines()
             if any(word in line for word in ("Extraction score", "Classification score", "Leaderboard"))]
    (out_dir / "score.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
