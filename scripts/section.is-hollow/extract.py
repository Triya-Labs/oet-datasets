#!/usr/bin/env python3
"""Read the square, rectangular and round hollow section tables of the pinned maker's catalogue.

Usage:  python -I scripts/section.is-hollow/extract.py <sources-dir> scripts/section.is-hollow/input/observations.csv

One row per size as printed: dimensions (mm), mass (kg/m) and area (cm2). Nothing is checked or changed here;
generate.py compares every row with the section's geometry. Nothing is typed by hand.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from sectionsrc import checked_files  # noqa: E402

FIELDS = ["shape", "a", "b", "t", "massText", "areaText", "where"]
_N = r"\d+(?:\.\d+)?"
# '100X50X4.0 8.59 10.95 ...': depth, width, thickness, mass, area
_BOX = re.compile(rf"(?<!\S)({_N})X({_N})X({_N}) (\d+\.\d+) (\d+\.\d+)(?!\S)")
# '60.30 4.00 5.55 7.07 2148 28.17 ...': outside diameter, thickness, mass, area, inside volume (a whole number)
_ROUND = re.compile(r"(?<!\S)(\d+\.\d0) (\d+\.\d0) (\d+\.\d\d) (\d+\.\d\d) (\d+) (?=\d+\.\d\d)")


def num(t: str) -> str:
    """'4.0' -> '4', '60.30' -> '60.3'."""
    return re.sub(r"\.0+$", "", re.sub(r"(\.\d*?)0+$", r"\1", t)).rstrip(".")


def boxes(text: str, where: str) -> list[dict]:
    return [{"shape": "SHS" if num(m[1]) == num(m[2]) else "RHS", "a": num(m[1]), "b": num(m[2]), "t": num(m[3]),
             "massText": m[4], "areaText": m[5], "where": where} for m in _BOX.finditer(text)]


def rounds(text: str, where: str) -> list[dict]:
    return [{"shape": "CHS", "a": num(m[1]), "b": "", "t": num(m[2]), "massText": m[3], "areaText": m[4],
             "where": where} for m in _ROUND.finditer(text)]


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    import pdfplumber  # noqa: PLC0415 (only extraction needs it)

    path = checked_files(HERE / "sources.json", argv[1])["aplapollo"][0]
    rows = []
    with pdfplumber.open(str(path)) as pdf:
        for i, page in enumerate(pdf.pages):
            for line in (page.extract_text() or "").splitlines():
                rows += boxes(line, f"page {i + 1}")
                if "X" not in line:
                    rows += rounds(line, f"page {i + 1}")
    with open(argv[2], "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
