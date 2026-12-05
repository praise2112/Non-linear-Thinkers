"""Run the praise/deploy pipeline on one experiment's inputs, with its own Apertus cache, then score it.

Usage: explore/wt_deploy/.venv/bin/python explore/robust/run.py <experiment> --text-dir D --second-text-dir D
       --qr-dir D --ids CSV [--max-calls N]
Answers come from explore/out/robust/cache/<experiment>; with --max-calls above 0, a miss there is copied from
repo/.cache/apertus when that cache holds it (read only), else asked on the gateway. With --max-calls 0 the run
replays the experiment cache alone and a miss fails its invoice.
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
PIPELINE = ROOT / "explore/wt_deploy"
BASE_CACHE = ROOT / "repo/.cache/apertus"
sys.path[:0] = [str(PIPELINE / "src"), str(PIPELINE)]

from invoice_pipeline import __main__ as main_module  # noqa: E402
from invoice_pipeline import llm  # noqa: E402

assert str(PIPELINE) in main_module.__file__, main_module.__file__

parser = argparse.ArgumentParser()
parser.add_argument("experiment")
parser.add_argument("--text-dir", type=Path, required=True)
parser.add_argument("--second-text-dir", type=Path, required=True)
parser.add_argument("--qr-dir", type=Path, required=True)
parser.add_argument("--ids", type=Path, required=True)
parser.add_argument("--max-calls", type=int, default=0, help="gateway calls allowed; 0 means cache only")
parser.add_argument("--workers", type=int, default=8)
args = parser.parse_args()
for name in ("text_dir", "second_text_dir", "qr_dir", "ids"):
    setattr(args, name, getattr(args, name).absolute())

out_dir = ROOT / "explore/out/robust" / args.experiment
cache_dir = ROOT / "explore/out/robust/cache" / args.experiment
out_dir.mkdir(parents=True, exist_ok=True)
cache_dir.mkdir(parents=True, exist_ok=True)
os.environ.update({name: value for name, value in dotenv_values(ROOT / ".env").items() if value})

lock = threading.Lock()
counts = {"base_cache_copies": 0, "gateway_requests": 0}
original_cached_answer = llm.ApertusClient.cached_answer


class CallCapReached(OSError):
    pass


def layered_cached_answer(self, messages, schema, max_tokens):
    request = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    key = llm.hashlib.sha256(llm.json.dumps([request, schema], sort_keys=True).encode()).hexdigest()
    mine, base = self.cache_dir / f"{key}.json", BASE_CACHE / f"{key}.json"
    if not mine.exists():
        with lock:
            if args.max_calls and base.exists():
                shutil.copyfile(base, mine)
                counts["base_cache_copies"] += 1
            elif counts["gateway_requests"] >= args.max_calls:
                raise CallCapReached(f"cache miss and the {args.max_calls}-call cap is reached")
            else:
                counts["gateway_requests"] += 1
    return original_cached_answer(self, messages, schema, max_tokens)


llm.ApertusClient.cached_answer = layered_cached_answer
os.chdir(PIPELINE)
prediction = out_dir / "pred.csv"
sys.argv = ["invoice_pipeline", "--text-dir", str(args.text_dir),
            "--second-text-dir", str(args.second_text_dir), "--qr-dir", str(args.qr_dir),
            "--ids", str(args.ids), "--out", str(prediction), "--cache-dir", str(cache_dir),
            "--workers", str(args.workers)]
try:
    main_module.main()
except SystemExit as stop:
    print("pipeline exit:", stop)
print("experiment cache:", counts, flush=True)
score = subprocess.run(["make", "-s", "score", f"PREDICTIONS={prediction}", "ONLY_SUBMITTED=true"],
                       cwd=ROOT / "repo", capture_output=True, text=True)
lines = [line.split("| ")[-1] for line in (score.stdout + score.stderr).splitlines()
         if any(word in line for word in ("Extraction score", "Classification score", "Leaderboard"))]
(out_dir / "score.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
