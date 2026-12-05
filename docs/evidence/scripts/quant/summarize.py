"""One line per OCR run: GPU, s/page after the server is ready, weights GiB, KV used, and the linear kernels vLLM chose.

Usage: uv run python explore/quant/summarize.py <name>=<dir holding timings.txt, ocr.vllm.log, ocr/> [...]
"""
import re
import sys
from pathlib import Path


def summarize(name: str, out: Path) -> str:
    timings = dict(re.findall(r"(\w+)=(\S+)", (out / "timings.txt").read_text()))
    pages, total, ready = int(timings["pages"]), int(timings.get("ocr_seconds", 0)), int(timings.get("ready_seconds", 0))
    log = (out / "ocr.vllm.log").read_text(errors="replace")
    weights = re.search(r"Model loading took ([\d.]+) GiB", log)
    kernels = sorted(set(re.findall(r"\b(\w+(?:LinearKernel|Kernel))\b", log)))
    texts = len(list((out / "ocr").glob("*.txt")))
    return (f"{name:14} gpu={timings.get('gpu', '?')} texts={texts} s/page={(total - ready) / pages:.3f} "
            f"ready={ready}s weights={weights.group(1) if weights else '?'}GiB kernels={','.join(kernels) or '?'}")


def main():
    for spec in sys.argv[1:]:
        name, folder = spec.split("=", 1)
        print(summarize(name, Path(folder)))


if __name__ == "__main__":
    main()
