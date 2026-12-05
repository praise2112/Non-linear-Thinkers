"""Fetch finished variant jobs from the private dataset and print one row per variant.

Usage: uv run python explore/fastocr/summarize.py  (reads explore/fastocr/jobs.txt, last entry per variant wins)
"""
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[0] / "out/fastocr/jobs"
DATASET = "<hf-user>/invoice-ocr-bench"


def fetch(name: str) -> Path | None:
    local = OUT / name
    if (local / "jobs" / name / "out" / "timings.txt").exists():
        return local / "jobs" / name / "out"
    subprocess.run(["hf", "download", DATASET, "--repo-type", "dataset", "--include", f"jobs/{name}/out/*",
                    "--local-dir", str(local), "--format", "quiet"], capture_output=True)
    out = local / "jobs" / name / "out"
    return out if (out / "timings.txt").exists() else None


def summarize(variant: str, out: Path) -> str:
    timings = dict(re.findall(r"(\w+)=(\S+)", (out / "timings.txt").read_text()))
    pages, total = int(timings["pages"]), int(timings.get("ocr_seconds", 0))
    ready = int(timings.get("ready_seconds", 0))
    smi = [line.split(", ") for line in (out / "smi.csv").read_text().splitlines() if ", " in line]
    peak_mib = max(int(used) for used, _ in smi) if smi else 0
    log = (out / "ocr.vllm.log").read_text(errors="replace") if (out / "ocr.vllm.log").exists() else ""
    weights = re.search(r"Model loading took ([\d.]+) GiB", log)
    kv_gib = re.search(r"Extended KV cache to \d+ blocks \(([\d.]+) GiB\)", log)
    kv_peak = max((float(x) for x in re.findall(r"GPU KV cache usage: ([\d.]+)%", log)), default=0)
    running = max((int(x) for x in re.findall(r"Running: (\d+) reqs", log)), default=0)
    gen = [float(x) for x in re.findall(r"Avg generation throughput: ([\d.]+)", log)]
    ocr_log = (out / "ocr.log").read_text(errors="replace")
    cuts = ocr_log.count("cut at")
    texts = len(list((out / "ocr").glob("*.txt")))
    kv_used = float(kv_gib.group(1)) * kv_peak / 100 if kv_gib else 0
    steady = (total - ready) / pages if ready else 0
    return (f"{variant:20} texts={texts} total={total}s ready={ready}s s/page(total)={total / pages:.3f} "
            f"s/page(after ready)={steady:.3f} smi_peak={peak_mib / 1024:.1f}GiB weights="
            f"{weights.group(1) if weights else '?'}GiB kv_used_peak={kv_used:.1f}GiB "
            f"running_max={running} gen_tok/s_max={max(gen, default=0):.0f} cuts={cuts}")


def main():
    latest = {}
    for line in (HERE / "jobs.txt").read_text().splitlines():
        variant, name, _ = line.split()
        if name.startswith("fastocr-"):
            latest[variant] = name
    for variant, name in latest.items():
        out = fetch(name)
        print(summarize(variant, out) if out else f"{variant:20} not finished ({name})", flush=True)


if __name__ == "__main__":
    main()
