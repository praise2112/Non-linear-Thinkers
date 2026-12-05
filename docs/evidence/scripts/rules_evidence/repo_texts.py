"""ablate.py on the repo's own OCR of the 400 train invoices (repo/.cache/ocr/train), a second OCR run of the same PDFs.

Usage: uv run python explore/rules_evidence/repo_texts.py [rule ...]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import ablate  # noqa: E402

OCR = ablate.REPO / ".cache/ocr"
ablate.SETS = {"train": (OCR / "train", OCR / "train_paddle", ablate.ROOT / "data/train.csv")}
ablate.OUT = ablate.ROOT / "explore/out/rules_evidence/repo_texts"

if __name__ == "__main__":
    ablate.main()
