"""Rebuild PP-OCRv6 page text as layout rows: boxes on one visual line joined left to right.

Usage: uv run python explore/ocr_challenge/paddle_rows.py <dir of <id>.json> <out dir>
The json holds {"pages": [[{"text", "box": [x0, y0, x1, y1]}, ...], ...]}. Boxes in one row are
separated by spaces scaled to the horizontal gap, so label and value end up on the same line.
"""
import json
import sys
from pathlib import Path


def rows_of(lines):
    lines = sorted(lines, key=lambda line: (line["box"][1] + line["box"][3]) / 2)
    rows = []
    for line in lines:
        _, y0, _, y1 = line["box"]
        centre = (y0 + y1) / 2
        if rows:
            row_y0 = sum(item["box"][1] for item in rows[-1]) / len(rows[-1])
            row_y1 = sum(item["box"][3] for item in rows[-1]) / len(rows[-1])
            if abs(centre - (row_y0 + row_y1) / 2) < (row_y1 - row_y0) * 0.6:
                rows[-1].append(line)
                continue
        rows.append([line])
    return [sorted(row, key=lambda line: line["box"][0]) for row in rows]


def page_text(lines):
    out = []
    for row in rows_of(lines):
        height = max(item["box"][3] - item["box"][1] for item in row)
        text, last_x1 = "", None
        for item in row:
            if last_x1 is not None:
                gap = item["box"][0] - last_x1
                text += " " if gap < height else "   "
            text += item["text"]
            last_x1 = item["box"][2]
        out.append(text)
    return "\n".join(out)


def main():
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.glob("*.json")):
        pages = json.loads(path.read_text())["pages"]
        (target / f"{path.stem}.txt").write_text("\n\n".join(page_text(lines) for lines in pages) + "\n")


if __name__ == "__main__":
    main()
