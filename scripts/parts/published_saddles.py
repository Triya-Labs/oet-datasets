#!/usr/bin/env python3
"""Read the saddle sizes of four published worked examples into input/published-saddles.csv.

Usage: python -I scripts/parts/published_saddles.py <sources dir> [out.csv]

<sources dir> holds the PDFs named in SOURCES, downloaded once from their URLs. Each file's sha256 is checked and
every number is captured by a regular expression from the text (pdftotext -layout); none is typed here.
"""
from __future__ import annotations

import csv
import hashlib
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
COLUMNS = ["id", "od_mm", "width_mm", "web_mm", "wear_mm", "wear_width_mm", "base_mm", "base_length_mm", "ribs",
           "height_mm", "wear_arc_deg", "pair_kg", "url", "sha256"]

# id: (file, url, sha256, factor on the captured diameter/radius, {column: pattern})
SOURCES = {
    "compress-saddle-1": (
        "saddle.pdf", "http://files.engineering.com/files/abf84674-0e4e-453f-9033-e8121505d439/saddle.pdf",
        "fc10ebe1e6673fab4b432e44914acc87c84f9bc7e1b9ca429dd1dbe490371311", 2, {
            "od_mm": r"Vessel radius:\s+R = ([\d,]+)", "width_mm": r"Saddle width:\s+B = ([\d,]+)",
            "web_mm": r"Web plate thickness:\s+ts = ([\d,]+)", "wear_mm": r"Wear plate thickness:\s+tp = ([\d,]+)",
            "wear_width_mm": r"Wear plate width:\s+Wp = ([\d,]+)", "base_mm": r"Base plate thickness:\s+tb = ([\d,]+)",
            "base_length_mm": r"Base plate length:\s+E = ([\d,]+)", "ribs": r"Number of stiffener ribs:\s+n= ?(\d+)",
            "height_mm": r"Saddle height:\s+Hs = ([\d,]+)", "wear_arc_deg": r"Wear plate contact angle:\s+\S+ = (\d+)",
            "pair_kg": r"Weight of saddle pair\s+=([\d.]+)",
        }),
    "zenodo-1097060": (
        "zen.pdf", "https://zenodo.org/records/1097060/files/9999835.pdf?download=1", "d2653d3e9aec359b7ec23511fe17cae6e700e708b41ddc657c9b1d80fbb9fa8a", 2, {
            "od_mm": r"Vessel Mean Radius \(Rm\)\s+([\d.]+)", "width_mm": r"Saddle width \(b\)\s+([\d.]+)",
            "web_mm": r"Web thickness\s+(\d+)", "base_mm": r"Base plate thickness\s+(\d+)",
        }),
    "ijesat-1775892175": (
        "ij.pdf", "https://ijesat.com/ijesat/files/SADDLE_1775892175.pdf", "7bbced6fe5889f2a27af870fac4185f47d3c7bd3318ff2bc06a7c879c7557289", 1, {
            "od_mm": r"Inside Diameter\s+([\d.]+) mm", "width_mm": r"Saddle Width\s+([\d.]+)",
            "wear_mm": r"Wear Plate Thickness\s+([\d.]+)", "base_mm": r"Base Plate Thickness\s+([\d.]+)",
            "ribs": r"No\. of Ribs\s+(\d+)",
        }),
    "gohil-horizontal-vessel": (
        "umesh.pdf", "https://umeshg789.github.io/pdfs/Design%20Calculation%20Report_%20Horizontal%20Pressure%20"
        "Vessel%20(Division%201).pdf", "9d210c5a778db574b9a661435027ef9a6341ab3968d7a3b7779e01d775ea172e", 1, {
            "od_mm": r"Outside Diameter\s+Do\s+([\d,]+) mm", "width_mm": r"trial width of b = (\d+) mm",
            "web_mm": r"nominal web plate thickness \(t \) of ([\d.]+) mm", "wear_mm": r"wear plate sized at (\d+) mm",
            "wear_width_mm": r"mm thick, (\d+) mm wide", "base_mm": r"thickness of t\s+b\s+= ([\d.]+) mm",
            "base_length_mm": r"standard base plate length of ([\d,]+) mm",
            "height_mm": r"required centerline elevation of ([\d,]+) mm", "wear_arc_deg": r"sweeping (\d+)",
        }),
}


def main(argv: list[str]) -> int:
    src = pathlib.Path(argv[0])
    out = pathlib.Path(argv[1]) if len(argv) > 1 else HERE / "input/published-saddles.csv"
    rows = []
    for key, (name, url, sha, factor, patterns) in SOURCES.items():
        data = (src / name).read_bytes()
        got = hashlib.sha256(data).hexdigest()
        if got != sha:
            raise ValueError(f"{name}: sha256 {got}, expected {sha}")
        text = subprocess.run(["pdftotext", "-layout", str(src / name), "-"], check=True, capture_output=True,
                              text=True).stdout
        row = {"id": key, "url": url, "sha256": sha}
        for column, pattern in patterns.items():
            m = re.search(pattern, text)
            if not m:
                raise ValueError(f"{name}: no match for {column}")
            v = float(m.group(1).replace(",", ""))
            row[column] = f"{v * factor if column == 'od_mm' else v:g}"
        rows.append(row)
    rows.sort(key=lambda r: float(r["od_mm"]))
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, restval="", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} published saddles written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
