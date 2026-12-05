"""Build a routed text dir: photos from one OCR dir, every other capture kind from another.

Usage: uv run python explore/ocr_challenge/route.py <photo dir> <other dir> <out dir>
Capture kinds come from explore/out/fable/layouts.csv (text layer -> digital, dark or coloured border -> photo).
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def main():
    photo_dir, other_dir, out_dir = (Path(arg).resolve() for arg in sys.argv[1:4])
    out_dir.mkdir(parents=True, exist_ok=True)
    layouts = pd.read_csv(ROOT / "explore/out/fable/layouts.csv")
    for row in layouts.itertuples():
        source = (photo_dir if row.capture == "photo" else other_dir) / f"{row.id}.txt"
        target = out_dir / f"{row.id}.txt"
        target.unlink(missing_ok=True)
        target.symlink_to(source)
    print(layouts.capture.value_counts().to_dict())


if __name__ == "__main__":
    main()
