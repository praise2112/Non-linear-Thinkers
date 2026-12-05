"""Run the praise/deploy pipeline on fixed inputs with one cache dir, into explore/out/variance/<name>/.

Usage: python3 explore/variance/run.py <name> --text-dir D --second-text-dir D --qr-dir D
       [--ids CSV] [--cache-dir D] [--offline] [--workers N]
Without --cache-dir the run gets a fresh empty cache in <name>/cache. --offline runs the pipeline with no network
(unshare -rn), so any cache miss fails its invoice instead of calling Apertus.
"""
import argparse
import os
import subprocess
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
PIPELINE = ROOT / "explore/wt_deploy"

parser = argparse.ArgumentParser()
parser.add_argument("name")
parser.add_argument("--text-dir", type=Path, required=True)
parser.add_argument("--second-text-dir", type=Path, required=True)
parser.add_argument("--qr-dir", type=Path, required=True)
parser.add_argument("--ids", type=Path)
parser.add_argument("--cache-dir", type=Path)
parser.add_argument("--offline", action="store_true")
parser.add_argument("--workers", type=int, default=8)
args = parser.parse_args()

out_dir = ROOT / "explore/out/variance" / args.name
out_dir.mkdir(parents=True, exist_ok=True)
cache_dir = (args.cache_dir or out_dir / "cache").absolute()
if args.cache_dir is None and cache_dir.exists() and any(cache_dir.iterdir()):
    raise SystemExit(f"{cache_dir} is not empty; pick a new name")

env = {**os.environ, **{key: value for key, value in dotenv_values(ROOT / ".env").items() if value}}
env["PYTHONPATH"] = f"{PIPELINE / 'src'}:{PIPELINE}"
command = ["unshare", "-rn"] if args.offline else []
command += [str(PIPELINE / ".venv/bin/python"), "-m", "invoice_pipeline",
           "--text-dir", str(args.text_dir.absolute()), "--second-text-dir", str(args.second_text_dir.absolute()),
           "--qr-dir", str(args.qr_dir.absolute()), "--out", str(out_dir / "pred.csv"),
           "--cache-dir", str(cache_dir), "--workers", str(args.workers)]
if args.ids:
    command += ["--ids", str(args.ids.absolute())]
(out_dir / "command.txt").write_text(" ".join(command) + "\n")
with (out_dir / "run.log").open("w") as log:
    finished = subprocess.run(command, cwd=PIPELINE, env=env, stdout=log, stderr=subprocess.STDOUT)
print(args.name, "exit", finished.returncode)
print((out_dir / "run.log").read_text().splitlines()[-3:])
