"""Run the praise/date-country pipeline (explore/wt_datefix) on one input set from a fresh copy of a saved Apertus cache.

Usage: explore/wt_datefix/.venv/bin/python explore/datefix/run.py <name> --cache-src D --text-dir D --second-text-dir D
       --qr-dir D --ids CSV [--reuse D ...] [--max-calls N] [--score]
A miss in the run's cache is copied from a --reuse cache when one holds it, else asked on the gateway (counted, capped).
Outputs go to explore/out/datefix/<name>/, the cache to explore/out/datefix/cache/<name>/.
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
PIPELINE = ROOT / "explore/wt_datefix"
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
parser.add_argument("--reuse", type=Path, action="append", default=[])
parser.add_argument("--max-calls", type=int, default=600)
parser.add_argument("--score", action="store_true")
args = parser.parse_args()
args.reuse = [path.absolute() for path in args.reuse]
for name in ("cache_src", "text_dir", "second_text_dir", "qr_dir", "ids"):
    setattr(args, name, getattr(args, name).absolute())

out_dir = ROOT / "explore/out/datefix" / args.name
cache_dir = ROOT / "explore/out/datefix/cache" / args.name
out_dir.mkdir(parents=True, exist_ok=True)
if not cache_dir.exists():
    shutil.copytree(args.cache_src, cache_dir)
os.environ.update({name: value for name, value in dotenv_values(ROOT / ".env").items() if value})
assert os.environ["LLM_NAME"] == "apertus-v1-5-8b", os.environ["LLM_NAME"]

lock = threading.Lock()
counts = {"reuse_copies": 0, "gateway_requests": 0}
original_cached_answer = llm.ApertusClient.cached_answer


def layered_cached_answer(self, messages, schema, max_tokens):
    request = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    key = llm.hashlib.sha256(llm.json.dumps([request, schema], sort_keys=True).encode()).hexdigest()
    mine = self.cache_dir / f"{key}.json"
    if not mine.exists():
        with lock:
            reused = next((reuse / mine.name for reuse in args.reuse if (reuse / mine.name).exists()), None)
            if reused:
                shutil.copyfile(reused, mine)
                counts["reuse_copies"] += 1
            elif counts["gateway_requests"] >= args.max_calls:
                raise OSError(f"cache miss and the {args.max_calls}-call cap is reached")
            else:
                counts["gateway_requests"] += 1
    return original_cached_answer(self, messages, schema, max_tokens)


llm.ApertusClient.cached_answer = layered_cached_answer
os.chdir(PIPELINE)
prediction = out_dir / "pred.csv"
sys.argv = ["invoice_pipeline", "--text-dir", str(args.text_dir), "--second-text-dir", str(args.second_text_dir),
            "--qr-dir", str(args.qr_dir), "--ids", str(args.ids), "--out", str(prediction), "--cache-dir", str(cache_dir),
            "--workers", "8"]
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
