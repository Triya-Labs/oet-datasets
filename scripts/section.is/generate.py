#!/usr/bin/env python3
"""Build the section.is dataset from the committed observations table.

Usage:
  python -I scripts/section.is/generate.py scripts/section.is/input/observations.csv \
      datasets/section.is.json verification/section.is.json scripts/section.is/REVIEW.md

Rule (scripts/lib/sections.py consensus): a designation is kept only when at least two of the three readings of
the IS 808:1989 scan and the two steel suppliers' tables print agreeing masses, or when one of them does and
SP 6(1):1964 prints the same mass for it. SP 6(1) never gives the value.
Everything else is listed in REVIEW.md. Nothing is typed by hand.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import sectiongen  # noqa: E402

CONFIG = {
    "name": "section.is",
    "version": "1.1.0",
    "verifier": "script:section-is-crosscheck",
    "source": "Indian Standard hot-rolled sections: mass per metre extracted by scripts/section.is from IS 808:1989 "
              "(third revision); a row is kept only where two of these print the same mass: three readings of the "
              "scan (its own OCR text layer and two PaddleOCR re-reads), two steel suppliers' tables, and "
              "SP 6(1):1964 as the second of a pair",
    "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/section.is/SOURCE.md",
    "license": "Factual data from Indian Standards made public by Public.Resource.Org; attribution in "
               "scripts/section.is/SOURCE.md",
    "unitsIn": "kg/m",
    "compareConfirms": True,
    "note": "Nominal mass per metre (steel 7850 kg/m3) as printed in IS 808:1989. Labels: 'ISMB 200', 'ISJB 150', "
            "'ISLB 100', 'ISWB 150', 'ISHB 150', 'ISSC 200', 'ISMC 100', 'ISJC 100', 'ISLC 75', 'ISMCP 200', "
            "'ISA 50X50X6' (legs x thickness, mm); series 'ISA equal' / 'ISA unequal'. A heavier rolling of a size "
            "(IS 808 marks it * and asks for the mass when ordering) is labelled by its mass: 'ISHB 150 @ 30.6'. "
            "Sizes missing here have no second source that agrees; see REVIEW.md.",
    "seriesOrder": ["ISJB", "ISLB", "ISMB", "ISWB", "ISHB", "ISSC", "ISJC", "ISLC", "ISMC", "ISMCP",
                    "ISA equal", "ISA unequal"],
}


EDITION_NOTE = """**Edition: IS 808:1989** (maintainer's choice, 2026-12-01). `is808` is the scan's own OCR text
layer; `is808ocr` and `is808ocr6` are re-reads of the same scan with PaddleOCR PP-OCRv3 and PP-OCRv6 models
(`ocr.py`, committed as `input/is808-ocr*.txt`). `sandeep` and `mehta` (since 1.1.0) are steel suppliers' tables of the
same sections. A row is kept only where at least two of the five print the same mass and agreeing ones outnumber
dissenting ones; a reading of the scan must also match the area printed beside it (for angles the legs and
thickness too). SP 6(1):1964 (`sp6`) is the previous edition: it never gives a value, but where one of the five
stands alone and `sp6` prints the same mass, the row is kept (since 1.1.0).
Sizes listed as "single source" were read by one of them only; a human with the scan can add them."""


def main(argv):
    if len(argv) != 5:
        raise SystemExit(__doc__)
    sectiongen.run(argv[1], HERE / "sources.json", CONFIG, argv[2], argv[3], argv[4], EDITION_NOTE)


if __name__ == "__main__":
    main(sys.argv)
